#!/usr/bin/env python3
"""One-shot Protocol193 runner for the frozen selected19 R3 SFT diagnostic.

The module keeps model-free preparation, durable one-shot dispatch, training,
paired endpoint evaluation, and closeout in one auditable path.  It never
resumes or retries a claimed stage.
"""

from __future__ import annotations

import argparse
from contextlib import contextmanager
from datetime import datetime, timezone
import hashlib
import importlib
import json
import math
import os
from pathlib import Path
import shutil
import subprocess
import sys
import time
from typing import Any


REPO_ROOT = Path(__file__).resolve().parents[1]
R3_ROOT = Path("/mnt/data/ywj/experiments/r3_text_reconstructed_n20_20261002")
DATA_DIR = R3_ROOT / "data"
STATUS_ROOT = R3_ROOT / "status_protocol193_20261007"
RUN_ROOT = R3_ROOT / "runs/sft_protocol193_selected19_seed17_3epoch"
ENDPOINT_ROOT = R3_ROOT / "runs/endpoint_sft_protocol193_u15_seed17_eval40"
EXECUTION_BINDING = REPO_ROOT / "docs/evidence/r3_text_reconstructed_20261002/status/protocol193_20261007/execution_manifest_protocol193.json"
AUTHORIZATION = REPO_ROOT / "docs/evidence/r3_text_reconstructed_20261002/status/protocol193_20261007/R3_PROTOCOL193_MODEL_CALL_AUTHORIZED.json"
PROTOCOL_DOC = REPO_ROOT / "docs/193_R3_SELECTED19_SFT_AND_PAIRED_ENDPOINT.md"
TRAINER_PATH = REPO_ROOT / "scripts/r3_train_sft_protocol193.py"
ENDPOINT_WRAPPER_PATH = REPO_ROOT / "scripts/r3_eval_endpoint_protocol193.py"
SUPERVISOR_PATH = REPO_ROOT / "scripts/r3_sft_job_supervisor_protocol193.py"
PYTHON = "/mnt/data/ywj/rlsd_terminal_runtime08/venv/bin/python"
BASE_COMMIT = "35cd6df836a0ded088a5f9dc01c8762868f8e60a"
EXPECTED_TRAIN_MANIFEST = "e3bd0a7db32c46d2454a76b2db9ac5c632efc18edaae4e63e03f52934d3b4336"
EXPECTED_TRAIN_JSONL = "ad0f284b5ec5c6a72d49c492a589af3a594bc807701cee81e330f6cc6f707507"
EXPECTED_MODEL_INVENTORY = "3e1214d1d8bf3ca631dafe2b04462720e8003d463fff82fda0dccb110816ff4d"
EXPECTED_ENDPOINT_MANIFEST = "4493012d807081dfb1bcce7d7a8a714634a22739487dcbf0cd37a45a630840d4"
EXPECTED_PROTOCOL187_BINDING = "bccc4dc55b1be0d7c7722334025ecfa93c332b1b2df0602025f38ad8e1933dae"
EXPECTED_ATTEMPT05_RUN_STARTED = "3ff3de56af084ff96d9559b91bca5501415d7eaf72d8126946356ea9ee11f677"
EXPECTED_PROTOCOL189_ATTESTATION = "29dffd0365cf7c3e680b8a8daa029f280da54925a13eb3d3a90ab2c475660b01"
EXPECTED_RMSNORM_SOURCE = "c65e07bf21e00faee9b53d8599b5bfd4608174597320f359e0aa714e80ff51ff"
DISK_GUARD = 1_100_000_000_000
DISK_RESERVE = 50_000_000_000
JOB_TRAIN = "r3_sft_protocol193_training_seed17"
JOB_ENDPOINT = "r3_sft_protocol193_endpoint_seed17"
EXPECTED_HOST = "lh4090-node031"


def utc_now() -> str:
    return datetime.now(timezone.utc).isoformat()


def sha_bytes(raw: bytes) -> str:
    return hashlib.sha256(raw).hexdigest()


def sha_file(path: Path) -> str:
    digest = hashlib.sha256()
    with Path(path).open("rb") as handle:
        for chunk in iter(lambda: handle.read(4 * 1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def canonical_sha(value: Any) -> str:
    raw = json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=False).encode()
    return sha_bytes(raw)


@contextmanager
def override_class_callable(owner: type, name: str, replacement: Any):
    """Temporarily install a callable as staticmethod and restore the exact descriptor."""
    had_local_descriptor = name in owner.__dict__
    local_descriptor = owner.__dict__.get(name)
    original_callable = getattr(owner, name)
    if not callable(replacement):
        raise TypeError(f"replacement for {owner.__name__}.{name} must be callable")
    setattr(owner, name, staticmethod(replacement))
    try:
        yield original_callable
    finally:
        if had_local_descriptor:
            setattr(owner, name, local_descriptor)
        else:
            delattr(owner, name)
        restored = getattr(owner, name)
        if (
            (name in owner.__dict__) != had_local_descriptor
            or (had_local_descriptor and owner.__dict__.get(name) is not local_descriptor)
            or getattr(restored, "__func__", restored)
            is not getattr(original_callable, "__func__", original_callable)
        ):
            raise RuntimeError(f"{owner.__name__}.{name} descriptor was not restored exactly")


def read_json(path: Path) -> dict[str, Any]:
    if path.is_symlink() or not path.is_file():
        raise RuntimeError(f"required regular evidence file missing or unsafe: {path}")
    value = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(value, dict):
        raise RuntimeError(f"expected JSON object: {path}")
    return value


def write_new_json(path: Path, value: dict[str, Any], *, mode: int = 0o644) -> None:
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    raw = (json.dumps(value, sort_keys=True, indent=2, ensure_ascii=False) + "\n").encode()
    fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, mode)
    with os.fdopen(fd, "wb") as handle:
        handle.write(raw)
        handle.flush()
        os.fsync(handle.fileno())
    parent_fd = os.open(path.parent, os.O_RDONLY)
    try:
        os.fsync(parent_fd)
    finally:
        os.close(parent_fd)


def require_absent(*paths: Path) -> None:
    present = [str(path) for path in paths if path.exists() or path.is_symlink()]
    if present:
        raise FileExistsError(f"Protocol193 one-shot paths must remain absent: {present}")


def require_expected_host_audit(audit: dict[str, Any]) -> None:
    if audit.get("host") != EXPECTED_HOST or audit.get("gpu_idle") is not True:
        raise RuntimeError(f"Protocol193 requires an idle audited host {EXPECTED_HOST}: {audit}")
    if int(audit.get("disk_projected_free_bytes", -1)) < DISK_GUARD:
        raise RuntimeError(f"Protocol193 1.1 TB disk guard failed: {audit}")
    if audit.get("related_processes"):
        raise RuntimeError(f"Protocol193 related process audit is not empty: {audit}")
    gpus = audit.get("gpus")
    if not isinstance(gpus, list) or len(gpus) != 8 or sorted(item.get("index", -1) for item in gpus) != list(range(8)) or any(
        item.get("memory_used_mib") != 0 or item.get("utilization_percent", DISK_GUARD) > 5
        for item in gpus
    ):
        raise RuntimeError(f"Protocol193 requires 8 idle RTX4090 devices: {audit}")


def import_runtime_modules():
    sys.path.insert(0, str(REPO_ROOT / "scripts"))
    try:
        trainer = importlib.import_module("r3_train_sft_protocol193")
        endpoint = importlib.import_module("r3_eval_endpoint_protocol193")
        supervisor = importlib.import_module("r3_sft_job_supervisor_protocol193")
    finally:
        sys.path.remove(str(REPO_ROOT / "scripts"))
    configure_modules(trainer, endpoint)
    return trainer, endpoint, supervisor


def configure_modules(trainer: Any, endpoint: Any) -> None:
    trainer.PROJECT_ROOT = REPO_ROOT
    trainer.RUN_DIR = RUN_ROOT
    trainer.PROTOCOL193_EXECUTION_MANIFEST = DATA_DIR / "execution_manifest_protocol193.json"
    trainer.PREFLIGHT = STATUS_ROOT / "training_preflight.json"
    trainer.SFT_ENDPOINT_RUN = ENDPOINT_ROOT

    endpoint.REPO_ROOT = REPO_ROOT
    endpoint.R3_ROOT = R3_ROOT
    endpoint.DATA_DIR = DATA_DIR
    endpoint.TRAIN_MANIFEST = DATA_DIR / "training_manifest.json"
    endpoint.PAIRED_MANIFEST = REPO_ROOT / "docs/evidence/r3_text_reconstructed_20261002/manifests/paired_n20_endpoint_manifest.json"
    endpoint.MODEL_INVENTORY = REPO_ROOT / "docs/evidence/r3_text_reconstructed_20261002/manifests/qwen3_8b_model_inventory.json"
    endpoint.STATUS_DIR = STATUS_ROOT
    endpoint.SFT_TRAIN_RUN = RUN_ROOT
    endpoint.SFT_RUN = ENDPOINT_ROOT
    endpoint.TASK03_RUNTIME = REPO_ROOT / "docs/evidence/formal_v23_weekly_task03_grpo_length_20260928_build04/runtime"
    endpoint.TASK03_CORE = endpoint.TASK03_RUNTIME / "task03_eval.py"
    endpoint.FROZEN_ADAPTER_DIR = endpoint.TASK03_RUNTIME
    endpoint.FROZEN_OVERLAY = endpoint.TASK03_RUNTIME / "terminal_overlay"


def source_bindings(trainer: Any) -> dict[str, str]:
    """Use the trainer's single canonical hash map in every authorization path."""
    return trainer.execution_source_hashes()


def validate_binding_and_authorization(trainer: Any) -> tuple[dict[str, Any], dict[str, Any]]:
    binding = read_json(EXECUTION_BINDING)
    authorization = read_json(AUTHORIZATION)
    manifest = json.loads((DATA_DIR / "training_manifest.json").read_text(encoding="utf-8"))
    observed_sources = source_bindings(trainer)
    expected_binding = {
        "status": "R3_PROTOCOL193_EXECUTION_BINDING_FROZEN",
        "protocol": "Protocol193",
        "base_commit": BASE_COMMIT,
        "r3_execution_commit": BASE_COMMIT,
        "legacy_protocol187_execution_manifest_sha256": EXPECTED_PROTOCOL187_BINDING,
        "original_training_manifest_sha256": EXPECTED_TRAIN_MANIFEST,
        "training_jsonl_sha256": EXPECTED_TRAIN_JSONL,
        "model_inventory_sha256": EXPECTED_MODEL_INVENTORY,
        "model_config_sha256": "f7c4eadfbbf522470667b797a3c89be2524832d2d599797248dc304fff447c30",
        "endpoint_manifest_sha256": EXPECTED_ENDPOINT_MANIFEST,
        "base_endpoint_evidence_sha256": trainer.EXPECTED_BASE_ENDPOINT_EVIDENCE_SHA256,
        "runtime_identity": trainer.runtime_identity(),
        "training_run_root": str(RUN_ROOT),
        "endpoint_run_root": str(ENDPOINT_ROOT),
        "status_root": str(STATUS_ROOT),
        "model_path": str(trainer.MODEL_DIR),
        "training_config": trainer.TRAINING_CONFIG,
        "execution_source_sha256": observed_sources,
        "authorization_sha256": sha_file(AUTHORIZATION),
    }
    if any(binding.get(key) != value for key, value in expected_binding.items()):
        raise RuntimeError("Protocol193 execution binding differs from committed frozen inputs/source/roots")
    trainer_binding_path = DATA_DIR / "execution_manifest_protocol193.json"
    trainer_binding = read_json(trainer_binding_path)
    if trainer_binding != binding or sha_file(trainer_binding_path) != sha_file(EXECUTION_BINDING):
        raise RuntimeError("server training-data binding is not byte-identical to the committed Protocol193 binding")
    expected_auth = {
        "status": "R3_PROTOCOL193_MODEL_CALL_AUTHORIZED",
        "protocol": "Protocol193",
        "scope": "one_fresh_selected19_sft_and_one_frozen_40_key_endpoint",
        "base_commit": BASE_COMMIT,
        "training_config": trainer.TRAINING_CONFIG,
        "training_manifest_sha256": EXPECTED_TRAIN_MANIFEST,
        "training_jsonl_sha256": EXPECTED_TRAIN_JSONL,
        "model_inventory_sha256": EXPECTED_MODEL_INVENTORY,
        "model_config_sha256": "f7c4eadfbbf522470667b797a3c89be2524832d2d599797248dc304fff447c30",
        "endpoint_manifest_sha256": EXPECTED_ENDPOINT_MANIFEST,
        "legacy_protocol187_execution_manifest_sha256": EXPECTED_PROTOCOL187_BINDING,
        "base_endpoint_evidence_sha256": trainer.EXPECTED_BASE_ENDPOINT_EVIDENCE_SHA256,
        "runtime_identity": trainer.runtime_identity(),
        "source_bindings": observed_sources,
        "training_run_root": str(RUN_ROOT),
        "endpoint_run_root": str(ENDPOINT_ROOT),
        "status_root": str(STATUS_ROOT),
        "one_shot": {"training_dispatches": 1, "endpoint_dispatches": 1, "resume": False, "retry": False},
        "forbidden": ["TASK04", "R4", "extra_seed", "blind", "Terminal-Bench", "credit_experiments", "cleanup"],
    }
    if set(authorization) != set(expected_auth) or any(
        authorization.get(key) != value for key, value in expected_auth.items()
    ):
        raise RuntimeError("Protocol193 authorization does not exactly match the one-run scope")
    if manifest.get("r3_execution_commit") != BASE_COMMIT:
        raise RuntimeError("frozen R3 training manifest base execution commit mismatch")
    return binding, authorization


def verify_preserved_prior_evidence() -> dict[str, str]:
    closed190 = R3_ROOT / "status_protocol190_20261005"
    for name, digest in {
        "r3_sft_protocol190_training_seed17.claim.json": "c601fd0449f158f4df16385194a4290f2571c00b86af66e9391f1c9a0d73d905",
        "r3_sft_protocol190_training_seed17.stdout_stderr.log": "b0ce3108f30abc182c630ede199ca41ce1268c26b5bf6fb45608db665b121b5c",
    }.items():
        path = closed190 / name
        if path.is_symlink() or not path.is_file() or sha_file(path) != digest:
            raise RuntimeError("closed Protocol190 evidence is missing or changed")
    attempt05 = R3_ROOT / "runs/sft_attempt05_selective_logits_seed17_3epoch/RUN_STARTED.json"
    if attempt05.is_symlink() or not attempt05.is_file() or sha_file(attempt05) != EXPECTED_ATTEMPT05_RUN_STARTED:
        raise RuntimeError("closed Protocol187 attempt05 marker is missing or changed")
    p189 = REPO_ROOT / "docs/evidence/r3_text_reconstructed_20261002/status/protocol189_premodel_20261005/premodel_dryrun_attestation.json"
    if p189.is_symlink() or not p189.is_file() or sha_file(p189) != EXPECTED_PROTOCOL189_ATTESTATION:
        raise RuntimeError("sealed Protocol189 rehearsal evidence is missing or changed")
    return {"protocol187_attempt05_run_started_sha256": sha_file(attempt05), "protocol189_attestation_sha256": sha_file(p189)}


def require_model_free_imports() -> None:
    blocked = {"torch", "ray", "transformers", "vllm"}.intersection(sys.modules)
    if blocked:
        raise RuntimeError(f"model/runtime imports occurred before the Protocol193 dispatch boundary: {sorted(blocked)}")


def training_preflight() -> dict[str, Any]:
    require_model_free_imports()
    require_absent(STATUS_ROOT, RUN_ROOT, ENDPOINT_ROOT)
    prior = verify_preserved_prior_evidence()
    trainer, _, _ = import_runtime_modules()
    binding, authorization = validate_binding_and_authorization(trainer)
    with __import__("contextlib").redirect_stdout(__import__("io").StringIO()):
        trainer.preflight()
    trainer_preflight = read_json(trainer.PREFLIGHT)
    require_expected_host_audit(trainer_preflight["live_host_audit"])
    if "torch" in sys.modules:
        raise RuntimeError("Protocol193 trainer model-free preflight imported torch")
    record = {
        "status": "R3_PROTOCOL193_MODEL_FREE_TRAINING_PREFLIGHT_PASS",
        "protocol": "Protocol193",
        "created_utc": utc_now(),
        "host": __import__("socket").gethostname(),
        "protocol193_execution_binding_sha256": sha_file(EXECUTION_BINDING),
        "protocol193_authorization_sha256": sha_file(AUTHORIZATION),
        "source_bindings": source_bindings(trainer),
        "preserved_prior_evidence": prior,
        "training_manifest_sha256": EXPECTED_TRAIN_MANIFEST,
        "training_jsonl_sha256": EXPECTED_TRAIN_JSONL,
        "model_inventory_sha256": EXPECTED_MODEL_INVENTORY,
        "endpoint_manifest_sha256": EXPECTED_ENDPOINT_MANIFEST,
        "training_config": trainer.TRAINING_CONFIG,
        "examples": 19,
        "action_label_tokens_per_epoch": 16029,
        "action_label_token_presentations": 48087,
        "target_optimizer_updates": 15,
        "training_root_absent": True,
        "endpoint_root_absent": True,
        "trainer_preflight_sha256": sha_file(trainer.PREFLIGHT),
        "trainer_preflight": trainer_preflight,
        "execution_binding_canonical_sha256": canonical_sha(binding),
        "authorization_scope": authorization["scope"],
        "model_loads": 0,
        "model_forwards": 0,
        "generation_requests": 0,
        "optimizer_updates": 0,
        "critic_calls": 0,
        "teacher_forwards": 0,
        "endpoint_trajectories": 0,
    }
    write_new_json(STATUS_ROOT / "protocol193_training_preflight_attestation.json", record)
    return record


def launch_audit() -> dict[str, Any]:
    trainer, _, _ = import_runtime_modules()
    binding, _ = validate_binding_and_authorization(trainer)
    preflight_path = STATUS_ROOT / "protocol193_training_preflight_attestation.json"
    preflight = read_json(preflight_path)
    if (
        preflight.get("status") != "R3_PROTOCOL193_MODEL_FREE_TRAINING_PREFLIGHT_PASS"
        or preflight.get("protocol193_execution_binding_sha256") != sha_file(EXECUTION_BINDING)
        or preflight.get("protocol193_authorization_sha256") != sha_file(AUTHORIZATION)
        or preflight.get("execution_binding_canonical_sha256") != canonical_sha(binding)
    ):
        raise RuntimeError("Protocol193 training preflight evidence changed")
    with __import__("contextlib").redirect_stdout(__import__("io").StringIO()) as captured:
        trainer.launch_audit_only()
    trainer_audit = json.loads(captured.getvalue())
    require_expected_host_audit(trainer_audit["live_host_audit"])
    if trainer_audit.get("optimizer_updates") != 0 or trainer_audit.get("model_loads") != 0:
        raise RuntimeError("Protocol193 immediate training audit is not model-free")
    record = {
        "status": "R3_PROTOCOL193_TRAINING_LAUNCH_AUDIT_PASS",
        "created_utc": utc_now(),
        "trainer_audit": trainer_audit,
        "trainer_audit_canonical_sha256": canonical_sha(trainer_audit),
        "protocol193_authorization_sha256": sha_file(AUTHORIZATION),
        "protocol193_execution_binding_sha256": sha_file(EXECUTION_BINDING),
        "model_loads": 0,
        "model_forwards": 0,
        "generation_requests": 0,
        "optimizer_updates": 0,
        "critic_calls": 0,
        "teacher_forwards": 0,
        "endpoint_trajectories": 0,
    }
    write_new_json(STATUS_ROOT / "protocol193_training_launch_audit.json", record)
    return record


def safe_job_environment() -> dict[str, str]:
    allowed = (
        "HOME", "PATH", "LANG", "LC_ALL", "LD_LIBRARY_PATH", "CUDA_HOME", "CUDA_PATH",
        "NCCL_SOCKET_IFNAME", "NCCL_IB_DISABLE", "OMP_NUM_THREADS", "MKL_NUM_THREADS",
    )
    env = {key: os.environ[key] for key in allowed if key in os.environ}
    env["PATH"] = os.environ.get("PATH", f"{Path(PYTHON).parent}:/usr/local/bin:/usr/bin:/bin")
    env["HOME"] = os.environ.get("HOME", str(Path.home()))
    env["PYTHONUNBUFFERED"] = "1"
    env["PYTORCH_CUDA_ALLOC_CONF"] = "expandable_segments:True"
    env["PYTHONPATH"] = os.pathsep.join(
        (str(REPO_ROOT / "scripts"), str(R3_ROOT / "source"), str(REPO_ROOT / "src"))
    )
    env["CUDA_VISIBLE_DEVICES"] = "0,1,2,3"
    if os.environ.get("PYTORCH_ALLOC_CONF"):
        raise RuntimeError("conflicting PYTORCH_ALLOC_CONF is set")
    return env


def require_claimed_child(stage: str) -> dict[str, str]:
    jobs = {
        "training": (JOB_TRAIN, "r3_sft_protocol193_training_seed17", "R3_PROTOCOL193_TRAINING_DISPATCH_CLAIMED"),
        "endpoint": (JOB_ENDPOINT, "r3_sft_protocol193_endpoint_seed17", "R3_PROTOCOL193_ENDPOINT_DISPATCH_CLAIMED"),
    }
    if stage not in jobs:
        raise ValueError(stage)
    job_id, session_name, attestation_status = jobs[stage]
    claim_path = STATUS_ROOT / f"{job_id}.claim.json"
    if (
        os.environ.get("R3_PROTOCOL193_STAGE") != stage
        or os.environ.get("R3_PROTOCOL193_JOB_ID") != job_id
        or os.environ.get("R3_PROTOCOL193_CLAIM_PATH") != str(claim_path)
        or os.environ.get("R3_PROTOCOL193_AUTHORIZATION_SHA256") != sha_file(AUTHORIZATION)
        or os.environ.get("R3_PROTOCOL193_EXECUTION_BINDING_SHA256") != sha_file(EXECUTION_BINDING)
    ):
        raise RuntimeError(f"Protocol193 {stage} requires the exact one-shot dispatched child environment")
    for path in (claim_path, STATUS_ROOT / f"{job_id}.claim_attestation.json", STATUS_ROOT / f"{job_id}.tmux_submission_attempted.json"):
        if path.is_symlink() or not path.is_file():
            raise RuntimeError(f"Protocol193 {stage} child claim evidence is missing or unsafe: {path}")
    claim = read_json(claim_path)
    if (
        claim.get("status") != "R3_JOB_DISPATCH_CLAIMED"
        or claim.get("protocol") != "Protocol193"
        or claim.get("stage") != stage
        or claim.get("job_id") != job_id
        or claim.get("session_name") != session_name
        or claim.get("cwd") != str(REPO_ROOT)
        or claim.get("retry_permitted") is not False
        or claim.get("resume_permitted") is not False
        or claim.get("authorization_sha256") != sha_file(AUTHORIZATION)
        or claim.get("execution_binding_sha256") != sha_file(EXECUTION_BINDING)
        or claim.get("environment_sha256") != canonical_sha(claim.get("environment"))
    ):
        raise RuntimeError(f"Protocol193 {stage} claim is not the exact frozen dispatch")
    expected_argv = (
        [
            PYTHON, "-m", "torch.distributed.run", "--standalone", "--nnodes=1",
            "--nproc_per_node=4", "--max_restarts=0", str(Path(__file__).resolve()), "training-child",
        ]
        if stage == "training"
        else [PYTHON, str(Path(__file__).resolve()), "endpoint-child"]
    )
    if claim.get("argv") != expected_argv:
        raise RuntimeError(f"Protocol193 {stage} child argv differs from the frozen one-shot command")
    for key in (
        "R3_PROTOCOL193_STAGE",
        "R3_PROTOCOL193_JOB_ID",
        "R3_PROTOCOL193_CLAIM_PATH",
        "R3_PROTOCOL193_AUTHORIZATION_SHA256",
        "R3_PROTOCOL193_EXECUTION_BINDING_SHA256",
    ):
        if claim.get("environment", {}).get(key) != os.environ.get(key):
            raise RuntimeError(f"Protocol193 {stage} child env does not match its durable claim")
    if (
        claim.get("environment", {}).get("CUDA_VISIBLE_DEVICES") != "0,1,2,3"
        or claim.get("environment", {}).get("PYTORCH_CUDA_ALLOC_CONF") != "expandable_segments:True"
        or claim.get("environment", {}).get("PYTHONPATH")
        != os.pathsep.join((str(REPO_ROOT / "scripts"), str(R3_ROOT / "source"), str(REPO_ROOT / "src")))
    ):
        raise RuntimeError(f"Protocol193 {stage} child runtime environment differs from the frozen profile")
    attestation = read_json(STATUS_ROOT / f"{job_id}.claim_attestation.json")
    if (
        attestation.get("status") != attestation_status
        or attestation.get("claim_sha256") != sha_file(claim_path)
        or attestation.get("retry_permitted") is not False
        or attestation.get("resume_permitted") is not False
    ):
        raise RuntimeError(f"Protocol193 {stage} claim attestation mismatch")
    require_expected_host_audit(claim.get("fresh_host_audit", {}))
    require_expected_host_audit(attestation.get("fresh_host_audit", {}))
    if attestation.get("fresh_host_audit") != claim.get("fresh_host_audit"):
        raise RuntimeError(f"Protocol193 {stage} claim audit differs between claim and attestation")
    submission = read_json(STATUS_ROOT / f"{job_id}.tmux_submission_attempted.json")
    if (
        submission.get("status") != "R3_JOB_TMUX_SUBMISSION_ATTEMPTED"
        or submission.get("job_id") != job_id
        or submission.get("claim_sha256") != sha_file(claim_path)
        or submission.get("retry_permitted") is not False
    ):
        raise RuntimeError(f"Protocol193 {stage} tmux submission marker mismatch")
    return {
        "claim_sha256": sha_file(claim_path),
        "claim_attestation_sha256": sha_file(STATUS_ROOT / f"{job_id}.claim_attestation.json"),
        "submission_sha256": sha_file(STATUS_ROOT / f"{job_id}.tmux_submission_attempted.json"),
    }


def dispatch(stage: str) -> dict[str, Any]:
    if stage not in {"training", "endpoint"}:
        raise ValueError(stage)
    trainer, endpoint, supervisor = import_runtime_modules()
    validate_binding_and_authorization(trainer)
    if stage == "training":
        if not (STATUS_ROOT / "protocol193_training_preflight_attestation.json").is_file():
            raise RuntimeError("Protocol193 pre-model training preflight is absent")
        require_absent(STATUS_ROOT / "protocol193_training_launch_audit.json")
        launch_audit()
        require_absent(RUN_ROOT, ENDPOINT_ROOT)
        fresh = trainer.live_host_audit()
        require_expected_host_audit(fresh)
        job_id = JOB_TRAIN
        session_name = "r3_sft_protocol193_training_seed17"
        argv = [
            PYTHON, "-m", "torch.distributed.run", "--standalone", "--nnodes=1",
            "--nproc_per_node=4", "--max_restarts=0", str(Path(__file__).resolve()), "training-child",
        ]
        dispatch_status = "R3_PROTOCOL193_TRAINING_DISPATCH_CLAIMED"
    else:
        verify_training_completion(trainer)
        endpoint_preflight = read_json(STATUS_ROOT / "sft_endpoint_preflight.json")
        endpoint_attestation = read_json(STATUS_ROOT / "protocol193_endpoint_preflight_attestation.json")
        if endpoint_preflight.get("status") != "R3_PAIRED_ENDPOINT_MODEL_FREE_PREFLIGHT_PASS":
            raise RuntimeError("Protocol193 frozen SFT endpoint preflight is absent")
        if endpoint_preflight.get("paired_manifest_sha256") != EXPECTED_ENDPOINT_MANIFEST:
            raise RuntimeError("Protocol193 endpoint preflight is bound to another manifest")
        if (
            endpoint_attestation.get("status") != "R3_PROTOCOL193_ENDPOINT_MODEL_FREE_PREFLIGHT_PASS"
            or endpoint_attestation.get("endpoint_preflight_sha256") != sha_file(STATUS_ROOT / "sft_endpoint_preflight.json")
            or endpoint_attestation.get("paired_endpoint_manifest_sha256") != EXPECTED_ENDPOINT_MANIFEST
            or endpoint_attestation.get("training_seal", {}).get("status") != "R3_PROTOCOL193_SFT_15_UPDATES_VALIDATED"
        ):
            raise RuntimeError("Protocol193 endpoint-specific preflight attestation is missing or changed")
        fresh = endpoint.live_host_audit(ENDPOINT_ROOT)
        require_expected_host_audit(fresh)
        job_id = JOB_ENDPOINT
        session_name = "r3_sft_protocol193_endpoint_seed17"
        argv = [PYTHON, str(Path(__file__).resolve()), "endpoint-child"]
        dispatch_status = "R3_PROTOCOL193_ENDPOINT_DISPATCH_CLAIMED"
    claim_path = STATUS_ROOT / f"{job_id}.claim.json"
    result_path = STATUS_ROOT / f"{job_id}.dispatch.json"
    log_path = STATUS_ROOT / f"{job_id}.stdout_stderr.log"
    submission_path = STATUS_ROOT / f"{job_id}.tmux_submission_attempted.json"
    require_absent(claim_path, result_path, log_path, submission_path)
    environment = safe_job_environment()
    environment.update(
        {
            "R3_PROTOCOL193_STAGE": stage,
            "R3_PROTOCOL193_JOB_ID": job_id,
            "R3_PROTOCOL193_CLAIM_PATH": str(claim_path),
            "R3_PROTOCOL193_AUTHORIZATION_SHA256": sha_file(AUTHORIZATION),
            "R3_PROTOCOL193_EXECUTION_BINDING_SHA256": sha_file(EXECUTION_BINDING),
        }
    )
    payload = {
        "status": "R3_JOB_DISPATCH_CLAIMED",
        "protocol": "Protocol193",
        "stage": stage,
        "job_id": job_id,
        "session_name": session_name,
        "argv": argv,
        "cwd": str(REPO_ROOT),
        "environment": environment,
        "environment_sha256": canonical_sha(environment),
        "stdout_stderr_log": str(log_path),
        "supervisor_sha256": sha_file(SUPERVISOR_PATH),
        "dispatch_result_path": str(result_path),
        "authorization_sha256": sha_file(AUTHORIZATION),
        "execution_binding_sha256": sha_file(EXECUTION_BINDING),
        "fresh_host_audit": fresh,
        "created_utc": utc_now(),
        "retry_permitted": False,
        "resume_permitted": False,
    }
    # This exclusive, fsynced marker is the one-shot dispatch boundary.
    write_new_json(claim_path, payload, mode=0o600)
    write_new_json(
        STATUS_ROOT / f"{job_id}.claim_attestation.json",
        {
            "status": dispatch_status,
            "claim_sha256": sha_file(claim_path),
            "authorization_sha256": sha_file(AUTHORIZATION),
            "fresh_host_audit": fresh,
            "retry_permitted": False,
            "resume_permitted": False,
        },
    )
    record = supervisor.submit_tmux_supervisor(claim_path, SUPERVISOR_PATH)
    return {"status": "R3_PROTOCOL193_JOB_SUBMITTED", "stage": stage, "claim_sha256": sha_file(claim_path), "dispatch": record}


def verify_successful_job(stage: str) -> dict[str, str]:
    jobs = {
        "training": (JOB_TRAIN, "R3_PROTOCOL193_TRAINING_DISPATCH_CLAIMED"),
        "endpoint": (JOB_ENDPOINT, "R3_PROTOCOL193_ENDPOINT_DISPATCH_CLAIMED"),
    }
    if stage not in jobs:
        raise ValueError(stage)
    job_id, expected_attestation_status = jobs[stage]
    claim_path = STATUS_ROOT / f"{job_id}.claim.json"
    dispatch_path = STATUS_ROOT / f"{job_id}.dispatch.json"
    attestation_path = STATUS_ROOT / f"{job_id}.claim_attestation.json"
    submission_path = STATUS_ROOT / f"{job_id}.tmux_submission_attempted.json"
    child_exit_path = STATUS_ROOT / f"{job_id}.child_exit.json"
    for path in (claim_path, dispatch_path, attestation_path, submission_path, child_exit_path):
        if path.is_symlink() or not path.is_file():
            raise RuntimeError(f"Protocol193 {stage} one-shot completion evidence missing or unsafe: {path}")
    claim = read_json(claim_path)
    dispatch_record = read_json(dispatch_path)
    attestation = read_json(attestation_path)
    submission = read_json(submission_path)
    child_exit = read_json(child_exit_path)
    claim_sha = sha_file(claim_path)
    if (
        claim.get("status") != "R3_JOB_DISPATCH_CLAIMED"
        or claim.get("protocol") != "Protocol193"
        or claim.get("stage") != stage
        or claim.get("job_id") != job_id
        or claim.get("retry_permitted") is not False
        or claim.get("resume_permitted") is not False
        or dispatch_record.get("status") != "R3_JOB_TMUX_SUBMITTED"
        or dispatch_record.get("claim_sha256") != claim_sha
        or attestation.get("status") != expected_attestation_status
        or attestation.get("claim_sha256") != claim_sha
        or attestation.get("retry_permitted") is not False
        or attestation.get("resume_permitted") is not False
        or submission.get("status") != "R3_JOB_TMUX_SUBMISSION_ATTEMPTED"
        or submission.get("claim_sha256") != claim_sha
        or submission.get("retry_permitted") is not False
        or child_exit.get("status") != "R3_JOB_CHILD_EXITED"
        or child_exit.get("claim_sha256") != claim_sha
        or child_exit.get("return_code") != 0
    ):
        raise RuntimeError(f"Protocol193 {stage} job did not complete through its exact successful one-shot claim")
    _, _, supervisor = import_runtime_modules()
    inspected = supervisor.inspect_claim(claim_path)
    if inspected.get("status") != "EXITED_OK":
        raise RuntimeError(f"Protocol193 {stage} supervisor inspection is not EXITED_OK")
    return {
        "claim_sha256": claim_sha,
        "dispatch_sha256": sha_file(dispatch_path),
        "claim_attestation_sha256": sha_file(attestation_path),
        "submission_sha256": sha_file(submission_path),
        "child_exit_sha256": sha_file(child_exit_path),
    }


def training_child() -> None:
    require_claimed_child("training")
    trainer, _, _ = import_runtime_modules()
    validate_binding_and_authorization(trainer)
    import inspect
    import torch
    from transformers import AutoModelForCausalLM
    from transformers.models.qwen3.modeling_qwen3 import Qwen3RMSNorm

    norm_source = Path(inspect.getsourcefile(Qwen3RMSNorm) or "")
    if not norm_source.is_file() or sha_file(norm_source) != EXPECTED_RMSNORM_SOURCE:
        raise RuntimeError("pinned Qwen3 RMSNorm source hash mismatch")
    original_forward = Qwen3RMSNorm.forward
    compiled_forward = torch.compile(original_forward, fullgraph=True, dynamic=True)
    Qwen3RMSNorm.forward = compiled_forward
    rank_attestation_dir = STATUS_ROOT / "model_load_attestations"
    rank_attestation_dir.mkdir(parents=True, exist_ok=True)
    original_loader = AutoModelForCausalLM.from_pretrained

    def checked_loader(*args: Any, **kwargs: Any):
        if Qwen3RMSNorm.forward is not compiled_forward:
            raise RuntimeError("compiled RMSNorm must be active at model loading")
        checked = dict(kwargs)
        requested_backend = checked.get("attn_implementation")
        if requested_backend not in (None, "flash_attention_2"):
            raise RuntimeError(f"unexpected attention backend {requested_backend!r}")
        checked["attn_implementation"] = "flash_attention_2"
        model = original_loader(*args, **checked)
        config = model.config
        layers = int(getattr(config, "num_hidden_layers", -1))
        norms = sum(1 for module in model.modules() if isinstance(module, Qwen3RMSNorm))
        rank = int(os.environ.get("RANK", "-1"))
        marker = RUN_ROOT / "RUN_STARTED.json"
        from r3_qwen3_structure_candidate import validate_structure
        failures = {}
        structure = None
        try:
            structure = validate_structure(model, Qwen3RMSNorm)
        except ValueError as error:
            failures["structure"] = json.loads(str(error))
        if not 0 <= rank < 4:
            failures["rank"] = rank
        if os.environ.get("WORLD_SIZE") != "4":
            failures["world_size"] = os.environ.get("WORLD_SIZE")
        if marker.is_symlink() or not marker.is_file():
            failures["run_marker"] = str(marker)
        if any(p.dtype != torch.float32 for p in model.parameters()):
            failures["parameter_dtype"] = sorted({str(p.dtype) for p in model.parameters()})
        if any(not p.requires_grad for p in model.parameters()):
            failures["frozen_parameter"] = True
        if failures:
            evidence = {"status": "R3_PROTOCOL193_MODEL_LOAD_REJECTED", "rank": rank,
                        "layers": layers, "norms": norms, "failures": failures,
                        "optimizer_updates": 0, "generation_requests": 0}
            write_new_json(rank_attestation_dir / f"rank{rank}.failure.json", evidence)
            raise RuntimeError(json.dumps(evidence, sort_keys=True))
        write_new_json(
            rank_attestation_dir / f"rank{rank}.json",
            {
                "status": "R3_PROTOCOL193_MODEL_LOAD_PASS",
                "rank": rank,
                "world_size": 4,
                "model_type": getattr(config, "model_type", None),
                "attention_backend": getattr(config, "_attn_implementation", None),
                "qwen3_decoder_layers": layers,
                "qwen3_rmsnorm_module_count": norms,
                "structure": structure,
                "compiled_rmsnorm": True,
                "compiled_rmsnorm_source_sha256": sha_file(norm_source),
                "run_started_sha256": sha_file(marker),
                "model_config_sha256": sha_file(trainer.MODEL_DIR / "config.json"),
                "optimizer_updates": 0,
                "generation_requests": 0,
            },
        )
        return model

    try:
        with override_class_callable(AutoModelForCausalLM, "from_pretrained", checked_loader):
            trainer.train()
    finally:
        Qwen3RMSNorm.forward = original_forward


def verify_training_completion(trainer: Any | None = None) -> dict[str, Any]:
    if trainer is None:
        trainer, _, _ = import_runtime_modules()
    validate_binding_and_authorization(trainer)
    job_evidence = verify_successful_job("training")
    started_path = RUN_ROOT / "RUN_STARTED.json"
    complete_path = RUN_ROOT / "RUN_COMPLETE.json"
    export_path = RUN_ROOT / "exports/final_export_manifest.json"
    metrics_path = RUN_ROOT / "metrics/update_metrics.jsonl"
    for path in (started_path, complete_path, export_path, metrics_path):
        if path.is_symlink() or not path.is_file():
            raise RuntimeError(f"Protocol193 training evidence missing or unsafe: {path}")
    started, complete, export = (read_json(started_path), read_json(complete_path), read_json(export_path))
    base_evidence = trainer.verify_base_endpoint_evidence()
    updates = [json.loads(line) for line in metrics_path.read_text(encoding="utf-8").splitlines() if line]
    if (
        started.get("seed") != 17
        or started.get("world_size") != 4
        or started.get("target_optimizer_updates") != 15
        or started.get("training_config") != trainer.TRAINING_CONFIG
        or started.get("base_endpoint_evidence_sha256") != base_evidence
        or complete.get("status") != "R3_SFT_15_UPDATES_COMPLETE"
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
        or complete != {**export, "status": "R3_SFT_15_UPDATES_COMPLETE"}
        or export.get("training_manifest_sha256") != EXPECTED_TRAIN_MANIFEST
        or export.get("training_jsonl_sha256") != EXPECTED_TRAIN_JSONL
        or export.get("base_model_inventory_sha256") != EXPECTED_MODEL_INVENTORY
        or export.get("base_model_config_sha256") != "f7c4eadfbbf522470667b797a3c89be2524832d2d599797248dc304fff447c30"
        or export.get("protocol193_execution_manifest_sha256") != sha_file(DATA_DIR / "execution_manifest_protocol193.json")
        or export.get("model_calls") != 0
        or export.get("generation_requests") != 0
        or export.get("critic_calls") != 0
        or export.get("teacher_forwards") != 0
    ):
        raise RuntimeError("Protocol193 training does not satisfy the exact 15-update/U15 completion contract")
    return {
        "status": "R3_PROTOCOL193_SFT_15_UPDATES_VALIDATED",
        "run_started_sha256": sha_file(started_path),
        "run_complete_sha256": sha_file(complete_path),
        "export_manifest_sha256": sha_file(export_path),
        "update_metrics_sha256": sha_file(metrics_path),
        "optimizer_updates": len(updates),
        "action_label_token_presentations": 48087,
        "losses_finite": True,
        "final_only_u15": True,
        "export_path": str(RUN_ROOT / "exports/final_sft"),
        "model_calls": 0,
        "generation_requests": 0,
        "critic_calls": 0,
        "teacher_forwards": 0,
        "endpoint_trajectories": 0,
        "one_shot_job_evidence": job_evidence,
    }


def endpoint_preflight() -> dict[str, Any]:
    trainer, endpoint, _ = import_runtime_modules()
    validate_binding_and_authorization(trainer)
    training_seal = verify_training_completion(trainer)
    if ENDPOINT_ROOT.exists() or ENDPOINT_ROOT.is_symlink():
        raise FileExistsError("Protocol193 endpoint root already exists; no retry/resume")
    _, manifest, _, _, report, report_path = endpoint.build_preflight("SFT", perform_adapter_probe=False)
    if (
        manifest.get("evaluation", {}).get("trajectory_count") != 40
        or sha_file(endpoint.PAIRED_MANIFEST) != EXPECTED_ENDPOINT_MANIFEST
        or report.get("target_trajectories") != 40
        or report.get("optimizer_updates") != 0
        or report.get("critic_calls") != 0
        or report.get("teacher_forwards") != 0
    ):
        raise RuntimeError("Protocol193 SFT endpoint model-free preflight failed")
    require_expected_host_audit(report["fresh_host_audit"])
    write_new_json(report_path, report)
    record = {
        "status": "R3_PROTOCOL193_ENDPOINT_MODEL_FREE_PREFLIGHT_PASS",
        "created_utc": utc_now(),
        "training_seal": training_seal,
        "endpoint_preflight_sha256": sha_file(report_path),
        "paired_endpoint_manifest_sha256": EXPECTED_ENDPOINT_MANIFEST,
        "target_trajectories": 40,
        "model_loads": 0,
        "model_forwards": 0,
        "generation_requests": 0,
        "optimizer_updates": 0,
        "critic_calls": 0,
        "teacher_forwards": 0,
        "endpoint_trajectories": 0,
        "fresh_host_audit": report["fresh_host_audit"],
        "model_identity": report["evaluation_model_identity"],
    }
    write_new_json(STATUS_ROOT / "protocol193_endpoint_preflight_attestation.json", record)
    return record


def endpoint_child() -> None:
    require_claimed_child("endpoint")
    trainer, endpoint, _ = import_runtime_modules()
    validate_binding_and_authorization(trainer)
    verify_training_completion(trainer)
    endpoint.run_condition("SFT")


def seal_endpoint() -> dict[str, Any]:
    trainer, endpoint, _ = import_runtime_modules()
    validate_binding_and_authorization(trainer)
    training_seal = verify_training_completion(trainer)
    endpoint_job_evidence = verify_successful_job("endpoint")
    endpoint_seal = endpoint.validate_completed_endpoint(
        "R3_SFT_SEED17_FINAL_U15",
        EXPECTED_ENDPOINT_MANIFEST,
        "f7c4eadfbbf522470667b797a3c89be2524832d2d599797248dc304fff447c30",
        trainer.runtime_identity(),
        ENDPOINT_ROOT,
    )
    summary = read_json(ENDPOINT_ROOT / "summary.json")
    base_summary_path = R3_ROOT / "runs/endpoint_base_seed17_eval40/summary.json"
    base_summary = read_json(base_summary_path)
    rows = [
        row for line in (ENDPOINT_ROOT / "trajectories.jsonl").read_text(encoding="utf-8").splitlines()
        if line and "task_id" in (row := json.loads(line))
    ]
    base_rows = [
        row for line in (R3_ROOT / "runs/endpoint_base_seed17_eval40/trajectories.jsonl").read_text(encoding="utf-8").splitlines()
        if line and "task_id" in (row := json.loads(line))
    ]
    if len(rows) != 40 or len(base_rows) != 40:
        raise RuntimeError("Protocol193 paired endpoint requires exactly 40 canonical rows in both conditions")
    base_by_key = {(row["task_id"], row["eval_slot"], row["eval_seed"]): row for row in base_rows}
    if len(base_by_key) != 40:
        raise RuntimeError("frozen BASE endpoint contains duplicate paired identities")
    paired = []
    for row in rows:
        key = (row["task_id"], row["eval_slot"], row["eval_seed"])
        base = base_by_key.get(key)
        if base is None:
            raise RuntimeError(f"SFT endpoint row has no exact BASE pair: {key}")
        paired.append({"task_id": key[0], "eval_slot": key[1], "eval_seed": key[2], "base_success": base["reward"], "sft_success": row["reward"]})
    if len({(item["task_id"], item["eval_slot"], item["eval_seed"]) for item in paired}) != 40:
        raise RuntimeError("Protocol193 SFT endpoint contains duplicate paired identities")
    result = {
        "status": "R3_PROTOCOL193_SELECTED19_SFT_ENDPOINT_COMPLETE",
        "protocol": "Protocol193",
        "scope": "single_seed17_n20_in_pool_preliminary_text_reconstructed_supervision_diagnostic",
        "created_utc": utc_now(),
        "training": training_seal,
        "endpoint": endpoint_seal,
        "one_shot_job_evidence": endpoint_job_evidence,
        "base_endpoint_summary_sha256": sha_file(base_summary_path),
        "base_success_count": base_summary["success_count"],
        "sft_success_count": summary["success_count"],
        "sft_success_rate": summary["success_rate"],
        "paired_rows": paired,
        "base_only_successes": sum(item["base_success"] == 1 and item["sft_success"] == 0 for item in paired),
        "sft_only_successes": sum(item["base_success"] == 0 and item["sft_success"] == 1 for item in paired),
        "ties": sum(item["base_success"] == item["sft_success"] for item in paired),
        "parser_failure_count": summary["parser_failure_count"],
        "runtime_failure_count": summary["runtime_failure_count"],
        "timeout_count": summary["timeout_count"],
        "generation_requests": summary["model_calls"],
        "mean_turns": summary["mean_turns"],
        "paired_manifest_sha256": EXPECTED_ENDPOINT_MANIFEST,
        "optimizer_updates_during_evaluation": 0,
        "critic_calls_during_evaluation": 0,
        "teacher_forwards_during_evaluation": 0,
        "blind_evaluation_trajectories": 0,
        "formal_evaluation_trajectories": 0,
        "terminal_bench_trajectories": 0,
    }
    write_new_json(STATUS_ROOT / "protocol193_result_pack.json", result)
    return result


def status(stage: str) -> dict[str, Any]:
    _, _, supervisor = import_runtime_modules()
    job_id = JOB_TRAIN if stage == "training" else JOB_ENDPOINT if stage == "endpoint" else None
    if job_id is None:
        raise ValueError(stage)
    claim = STATUS_ROOT / f"{job_id}.claim.json"
    if not claim.exists() or claim.is_symlink():
        return {"status": "NOT_DISPATCHED", "stage": stage}
    return {"stage": stage, "job": supervisor.inspect_claim(claim)}


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("mode", choices=("preflight", "launch-audit", "dispatch-training", "training-child", "training-status", "training-validate", "endpoint-preflight", "dispatch-endpoint", "endpoint-child", "endpoint-status", "seal-endpoint"))
    args = parser.parse_args()
    if args.mode == "preflight":
        result = training_preflight()
    elif args.mode == "launch-audit":
        result = launch_audit()
    elif args.mode == "dispatch-training":
        result = dispatch("training")
    elif args.mode == "training-child":
        training_child()
        return
    elif args.mode == "training-status":
        result = status("training")
    elif args.mode == "training-validate":
        result = verify_training_completion()
    elif args.mode == "endpoint-preflight":
        result = endpoint_preflight()
    elif args.mode == "dispatch-endpoint":
        result = dispatch("endpoint")
    elif args.mode == "endpoint-child":
        endpoint_child()
        return
    elif args.mode == "endpoint-status":
        result = status("endpoint")
    else:
        result = seal_endpoint()
    print(json.dumps(result, sort_keys=True), flush=True)


if __name__ == "__main__":
    main()
