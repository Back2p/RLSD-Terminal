#!/usr/bin/env python3
"""One-shot Protocol197 runner for the frozen selected19 R3 SFT diagnostic.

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
import tempfile
import time
from typing import Any

from r3_protocol198_binding import (
    P197_GATE_E_FINAL_SHA256,
    P197_SOURCE_QUALIFICATION_SHA256,
    P198_ROOT as P198_ROOT_REL,
    P198_CARRY_FORWARD as P198_CARRY_FORWARD_REL,
    P198_GATE_E_INVENTORY as P198_GATE_E_INVENTORY_REL,
    P198_REVIEW_AUTHORIZATION as P198_REVIEW_AUTHORIZATION_REL,
    P198_SOURCE_DELTA_AUDIT as P198_SOURCE_DELTA_AUDIT_REL,
    P198_SOURCE_QUALIFICATION as P198_SOURCE_QUALIFICATION_REL,
    ZERO_ACTIVITY,
    require_zero_activity,
    p198_closeout_paths,
    p198_recovery_binding,
    require_exact_recovery_binding,
    sha256_file as p198_sha256_file,
    verify_git_blob_set,
)


REPO_ROOT = Path(__file__).resolve().parents[1]
R3_ROOT = Path("/mnt/data/ywj/experiments/r3_text_reconstructed_n20_20261002")
DATA_DIR = R3_ROOT / "data"
STATUS_ROOT = R3_ROOT / "status_protocol197_20261007"
RUN_ROOT = R3_ROOT / "runs/sft_protocol197_selected19_seed17_3epoch"
ENDPOINT_ROOT = R3_ROOT / "runs/endpoint_sft_protocol197_u15_seed17_eval40"
DATA_EXECUTION_BINDING = DATA_DIR / "execution_manifest_protocol197.json"
GATE_E_ROOT = STATUS_ROOT / "gate_e_model_load_only"
EXECUTION_BINDING = REPO_ROOT / "docs/evidence/r3_text_reconstructed_20261002/status/protocol197_20261007/execution_manifest_protocol197.json"
AUTHORIZATION = REPO_ROOT / "docs/evidence/r3_text_reconstructed_20261002/status/protocol197_20261007/R3_PROTOCOL197_MODEL_CALL_AUTHORIZED.json"
PROTOCOL_DOC = REPO_ROOT / "docs/196_R3_SELECTED19_SFT_U15_PAIRED40_EXECUTION.md"
TRAINER_PATH = REPO_ROOT / "scripts/r3_train_sft_protocol197.py"
ENDPOINT_WRAPPER_PATH = REPO_ROOT / "scripts/r3_eval_endpoint_protocol197.py"
SUPERVISOR_PATH = REPO_ROOT / "scripts/r3_sft_job_supervisor_protocol197.py"
SOURCE_QUALIFICATION = REPO_ROOT / "docs/evidence/r3_text_reconstructed_20261002/status/protocol197_20261007/qualification/source_qualification_v3.json"
GATE_D_TEST_EVIDENCE = REPO_ROOT / "docs/evidence/r3_text_reconstructed_20261002/status/protocol197_20261007/qualification/gate_d_exact_source_test_attestation_v3.json"
GATE_D_TEST_LOG = REPO_ROOT / "docs/evidence/r3_text_reconstructed_20261002/status/protocol197_20261007/qualification/gate_d_exact_source_test_output_v3.txt"
GATE_D_TORCHRUN_PROBE_ROOT = REPO_ROOT / "docs/evidence/r3_text_reconstructed_20261002/status/protocol197_20261007/qualification/gate_d_torchrun_environment_probe"
GATE_D_TORCHRUN_PROBE_CASES = (
    "legacy_unset", "explicit_one", "tampered_omp", "tampered_nccl",
    "tampered_allocator", "tampered_pythonpath",
)
GATE_D_TORCHRUN_PROBE_FILES = (GATE_D_TORCHRUN_PROBE_ROOT / "audit.json",) + tuple(
    path
    for case in GATE_D_TORCHRUN_PROBE_CASES
    for path in (
        GATE_D_TORCHRUN_PROBE_ROOT / case / "torchrun.log",
        *(GATE_D_TORCHRUN_PROBE_ROOT / case / f"rank{rank}.json" for rank in range(8)),
    )
)
GATE_E_FINAL_ATTESTATION = REPO_ROOT / "docs/evidence/r3_text_reconstructed_20261002/status/protocol197_20261007/qualification/gate_e_model_load_only_attestation.json"
GATE_E_READY_ATTESTATION = STATUS_ROOT / "gate_e_ready_to_load_attestation.json"
GATE_E_READY_MIRROR = REPO_ROOT / "docs/evidence/r3_text_reconstructed_20261002/status/protocol197_20261007/qualification/gate_e_ready_to_load_attestation.json"
P198_EVIDENCE_ROOT = REPO_ROOT / "docs/evidence/r3_text_reconstructed_20261002/status/protocol198_20261007"
P198_REQUALIFICATION_ROOT = P198_EVIDENCE_ROOT / "qualification/requalification_v6"
P198_SOURCE_QUALIFICATION = P198_REQUALIFICATION_ROOT / "source_qualification.json"
P198_SOURCE_DELTA_AUDIT = P198_REQUALIFICATION_ROOT / "source_delta_audit.json"
P198_CARRY_FORWARD = P198_REQUALIFICATION_ROOT / "carry_forward_certificate.json"
P198_GATE_E_INVENTORY = P198_REQUALIFICATION_ROOT / "original_gate_e_file_inventory.json"
P198_CLOSEOUT_REVERSE_VERIFICATION = P198_REQUALIFICATION_ROOT / "gate_e_closeout_github_reverse_verification.json"
P198_TRAINING_AUTH_REVERSE_VERIFICATION = P198_REQUALIFICATION_ROOT / "training_authorization_github_reverse_verification.json"
P198_TRAINING_AUTH_SEAL_ATTESTATION = P198_REQUALIFICATION_ROOT / "training_authorization_seal_attestation.json"
P198_REVIEW_AUTHORIZATION = REPO_ROOT / "docs/evidence/r3_text_reconstructed_20261002/status/protocol198_20261007/R3_PROTOCOL198_REVIEW_AUTHORIZATION.json"
P198_REVIEW_AUDIT = REPO_ROOT / "docs/evidence/r3_text_reconstructed_20261002/status/protocol198_20261007/review_audit.json"
P198_PROTOCOL_DOC = REPO_ROOT / "docs/198_R3_GATE_E_EVIDENCE_CLOSEOUT_AND_CONDITIONAL_CONTINUATION.md"
P197_GATE_E_LIFECYCLE_MIRROR_ROOT = REPO_ROOT / "docs/evidence/r3_text_reconstructed_20261002/status/protocol197_20261007/qualification/gate_e_model_load_only"
P197_GATE_E_LIFECYCLE_RUNTIME_ROOT = GATE_E_ROOT
GATE_AD_REVERSE_VERIFICATION = REPO_ROOT / "docs/evidence/r3_text_reconstructed_20261002/status/protocol197_20261007/qualification/gates_a_d_github_reverse_verification.json"
GATE_E_GITHUB_EVIDENCE = REPO_ROOT / "docs/evidence/r3_text_reconstructed_20261002/status/protocol197_20261007/qualification/gate_e_model_load_only_attestation.json"
P197_GATE_E_REVERSE_VERIFICATION_LEGACY = REPO_ROOT / "docs/evidence/r3_text_reconstructed_20261002/status/protocol197_20261007/qualification/gate_e_github_reverse_verification.json"
GATE_E_REVERSE_VERIFICATION = P198_CLOSEOUT_REVERSE_VERIFICATION
TRAINING_AUTH_REVERSE_VERIFICATION = REPO_ROOT / "docs/evidence/r3_text_reconstructed_20261002/status/protocol197_20261007/training_authorization_github_reverse_verification.json"
TRAINING_AUTH_SEAL_ATTESTATION = P198_TRAINING_AUTH_SEAL_ATTESTATION
GATE_B_EVIDENCE = REPO_ROOT / "docs/evidence/r3_text_reconstructed_20261002/status/protocol197_20261007/qualification/gate_b_8rank_cpu_gloo_rehearsal.json"
GATE_B_TEST_LOG = REPO_ROOT / "docs/evidence/r3_text_reconstructed_20261002/status/protocol197_20261007/qualification/gate_b_8rank_cpu_gloo_rehearsal_output.txt"
GATE_C_EVIDENCE = REPO_ROOT / "docs/evidence/r3_text_reconstructed_20261002/status/protocol197_20261007/qualification/gate_c_qwen3_meta_wrap_audit_final_source.json"
GATE_C_TEST_LOG = REPO_ROOT / "docs/evidence/r3_text_reconstructed_20261002/status/protocol197_20261007/qualification/gate_c_qwen3_meta_wrap_audit_output.txt"
PYTHON = "/mnt/data/ywj/rlsd_terminal_runtime08/venv/bin/python"
BASE_COMMIT = "35cd6df836a0ded088a5f9dc01c8762868f8e60a"
EXPECTED_TRAIN_MANIFEST = "e3bd0a7db32c46d2454a76b2db9ac5c632efc18edaae4e63e03f52934d3b4336"
EXPECTED_TRAIN_JSONL = "ad0f284b5ec5c6a72d49c492a589af3a594bc807701cee81e330f6cc6f707507"
EXPECTED_MODEL_INVENTORY = "3e1214d1d8bf3ca631dafe2b04462720e8003d463fff82fda0dccb110816ff4d"
EXPECTED_ENDPOINT_MANIFEST = "4493012d807081dfb1bcce7d7a8a714634a22739487dcbf0cd37a45a630840d4"
EXPECTED_PROTOCOL187_BINDING = "bccc4dc55b1be0d7c7722334025ecfa93c332b1b2df0602025f38ad8e1933dae"
EXPECTED_ATTEMPT05_RUN_STARTED = "3ff3de56af084ff96d9559b91bca5501415d7eaf72d8126946356ea9ee11f677"
EXPECTED_PROTOCOL189_ATTESTATION = "29dffd0365cf7c3e680b8a8daa029f280da54925a13eb3d3a90ab2c475660b01"
DISK_GUARD = 1_100_000_000_000
DISK_RESERVE = 50_000_000_000
JOB_TRAIN = "r3_sft_protocol197_training_seed17"
JOB_ENDPOINT = "r3_sft_protocol197_endpoint_seed17"
JOB_GATE_E = "r3_sft_protocol197_gate_e_load_only"
GATE_E_CLAIM_STATUS = "R3_PROTOCOL197_GATE_E_LOAD_ONLY_CLAIMED"
GATE_E_CLAIM_ATTESTATION_STATUS = "R3_PROTOCOL197_GATE_E_LOAD_ONLY_DISPATCH_CLAIMED"
GATE_E_CHILD_MODE = "gate-e-load-only-child"
EXPECTED_HOST = "lh4090-node031"
GATE_E_MIN_FREE_BYTES = 6 * 1024**3
SOURCE_PATHS = {
    "materializer": "scripts/r3_materialize_sft_data.py",
    "selective_logits": "scripts/r3_sft_selective_logits.py",
    "run_root_claim": "scripts/r3_sft_run_root.py",
    "trainer": "scripts/r3_train_sft_protocol197.py",
    "serializer": "src/terminal_rlsd/r3_sft.py",
    "distributed_batch": "src/terminal_rlsd/r3_distributed_batch.py",
    "fsdp_wrap_policy": "src/terminal_rlsd/r3_fsdp_wrap.py",
    "model_loading": "src/terminal_rlsd/r3_model_loading.py",
    "provenance_validator": "src/terminal_rlsd/provenance.py",
    "endpoint_wrapper": "scripts/r3_eval_endpoint_protocol197.py",
    "job_supervisor": "scripts/r3_sft_job_supervisor_protocol197.py",
    "protocol197_document": "docs/197_R3_ENVIRONMENT_CONTRACT_RECOVERY.md",
    "protocol197_executor": "scripts/r3_protocol197_executor.py",
    "rehearsal": "scripts/r3_protocol197_batch_padding_rehearsal.py",
    "meta_wrap_audit": "scripts/r3_protocol197_qwen3_meta_wrap_audit.py",
    "structure_validator": "scripts/r3_qwen3_structure_candidate.py",
    "distributed_batch_tests": "tests/test_r3_protocol197_distributed_batch.py",
    "fsdp_wrap_tests": "tests/test_r3_protocol197_fsdp_wrap.py",
    "model_loading_tests": "tests/test_r3_protocol197_model_loading.py",
    "scientific_parity_tests": "tests/test_r3_protocol197_scientific_parity.py",
    "gate_e_tests": "tests/test_r3_protocol197_gate_e.py",
        "torchrun_environment_helper": "scripts/r3_protocol197_environment.py",
    "torchrun_environment_probe": "tests/probes/r3_protocol197_torchrun_environment_probe.py",
}
P197_SOURCE_PATHS = {
    role: path for role, path in SOURCE_PATHS.items()
    if not role.startswith("protocol198_")
}
P198_SOURCE_PATHS = {
    **SOURCE_PATHS,
    "protocol198_binding_helper": "scripts/r3_protocol198_binding.py",
    "protocol198_gates_script": "scripts/r3_protocol198_gates.py",
    "protocol198_document": "docs/198_R3_GATE_E_EVIDENCE_CLOSEOUT_AND_CONDITIONAL_CONTINUATION.md",
    "protocol198_requalification_iteration2_document": "docs/199_PROTOCOL198_PRECLAIM_REQUALIFICATION_ITERATION_2.md",
    "protocol198_requalification_iteration3_document": "docs/200_PROTOCOL198_GATE_D_ZERO_ACTIVITY_FIX_AND_ITERATION_3.md",
    "protocol198_requalification_iteration4_document": "docs/201_PROTOCOL198_GATE_D_SHARED_ZERO_ACTIVITY_VALIDATOR_FIX_ITERATION_4.md",
    "protocol198_requalification_iteration5_document": "docs/202_PROTOCOL198_GATE_D_SOURCE_BINDING_ATTESTATION_FIX_ITERATION_5.md",
    "protocol198_requalification_iteration6_document": "docs/203_PROTOCOL198_AUTHORIZATION_SOURCE_MAP_CONTRACT_FIX_ITERATION_6.md",
    "protocol198_binding_tests": "tests/test_r3_protocol198_binding.py",
}
GATE_D_COMPILE_PATHS = tuple(sorted({path for path in SOURCE_PATHS.values() if path.endswith(".py")}))
PROTOCOL193_IMMUTABLE_SHA256 = {
    "claim": "43cc337b5b2fc1239b43324feeb8d9ab0f2a02bed7657b0a4e02b76c1a6e0295",
    "run_started": "f8465682159a1fe0b810db319d35388416510eeed8d8afee2ca2b6a454b05c04",
    "failure_log": "90939c610f3757efd70ed8b7872dbb1363f70c388bfa5034973f535620234a95",
}
PROTOCOL194_IMMUTABLE_SHA256 = {
    "gate_e_claim": "d77643955976664ffe7c290ac423113e12752af61cd0d842ffb143b27c3d3b32",
    "gate_e_claim_attestation": "802713c774f8945f9bd62400cc209b32103ed7f6b13643fa99164e7e9a4b2f5a",
}
PROTOCOL196_GATE_E_IMMUTABLE_SHA256 = {
    "r3_sft_protocol196_gate_e_load_only.child_exit.json": "9e5dbc3d1e7c540d5423a5a08607e28e31da4994c88aed57a036ac13f376a5c7",
    "r3_sft_protocol196_gate_e_load_only.child_launch_requested.json": "22030e1ebccda898a801a962600a793d7d8e1c2f9076c45218664e9632735b19",
    "r3_sft_protocol196_gate_e_load_only.child_process_started.json": "b998d24c5bc8d201cdd109c2c0f4be9b2050489a1649fe49efa355afb3dccab8",
    "r3_sft_protocol196_gate_e_load_only.claim.json": "c4ab9d2bef5c746e173773a1b8f4b33ed9d4416a0ac3dae4d8add29a65a4fab6",
    "r3_sft_protocol196_gate_e_load_only.claim_attestation.json": "6a3a92a06b047b87169c2862742c6cfb5640341bb06bec65e710f86680d199ec",
    "r3_sft_protocol196_gate_e_load_only.dispatch.json": "0e57e4d3695ddec7dd6f338b4f2f684963ca6e61c276eddcc34322cba7475b93",
    "r3_sft_protocol196_gate_e_load_only.stdout_stderr.log": "190fbbe02c5c014fbf4ac2d30035afb763598cbac7c98d8c5ea10c9b6115d296",
    "r3_sft_protocol196_gate_e_load_only.supervisor_claim.lock": "90ac94692fc633b47b68e47178732710ec613ca56e1a1de91516ac3377e6f96d",
    "r3_sft_protocol196_gate_e_load_only.tmux_submission_attempted.json": "009f91b44ad36e39576889f6737aa39ee32781bb610842a319f1e254c0a079d5",
}
GITHUB_REPOSITORY_URL = "git@github.com:Back2p/RLSD-Terminal.git"
GITHUB_BRANCH = "research/r3-protocol197-recovery"
GITHUB_REMOTE_REF = f"refs/remotes/origin/{GITHUB_BRANCH}"
GITHUB_REVERSE_FILE_SETS = {
    "gates-a-d": (
        SOURCE_QUALIFICATION,
        GATE_B_EVIDENCE,
        GATE_B_TEST_LOG,
        GATE_C_EVIDENCE,
        GATE_C_TEST_LOG,
        GATE_D_TEST_EVIDENCE,
        GATE_D_TEST_LOG,
        *GATE_D_TORCHRUN_PROBE_FILES,
        PROTOCOL_DOC,
    ),
    "gate-e": (
        SOURCE_QUALIFICATION,
        GATE_AD_REVERSE_VERIFICATION,
        GATE_E_READY_MIRROR,
        GATE_E_GITHUB_EVIDENCE,
    ),
    "training-authorization": (
        SOURCE_QUALIFICATION,
        GATE_AD_REVERSE_VERIFICATION,
        GATE_E_GITHUB_EVIDENCE,
        GATE_E_REVERSE_VERIFICATION,
        AUTHORIZATION,
        EXECUTION_BINDING,
    ),
}
GITHUB_REVERSE_RECORDS = {
    "gates-a-d": GATE_AD_REVERSE_VERIFICATION,
    "gate-e": P197_GATE_E_REVERSE_VERIFICATION_LEGACY,
    "training-authorization": TRAINING_AUTH_REVERSE_VERIFICATION,
}
GITHUB_REVERSE_STATUSES = {
    "gates-a-d": "R3_PROTOCOL197_GATES_A_D_GITHUB_REVERSE_VERIFIED",
    "gate-e": "R3_PROTOCOL197_GATE_E_GITHUB_REVERSE_VERIFIED",
    "training-authorization": "R3_PROTOCOL197_TRAINING_AUTH_GITHUB_REVERSE_VERIFIED",
}
P198_TEST_ATTESTATION = P198_REQUALIFICATION_ROOT / "model_free_suite_attestation.json"
P198_TEST_LOG = P198_REQUALIFICATION_ROOT / "model_free_suite_output.txt"
P198_GATE_D_PREFLIGHT = P198_REQUALIFICATION_ROOT / "gate_d_live_premodel_preflight.json"
P198_GATE_D_PREFLIGHT_LOG = P198_REQUALIFICATION_ROOT / "gate_d_live_premodel_preflight_output.json"
P198_TRAINING_AUTH_BINDING = P198_REQUALIFICATION_ROOT / "training_execution_binding.json"
P198_TRAINING_AUTHORIZATION = P198_REQUALIFICATION_ROOT / "R3_PROTOCOL198_MODEL_CALL_AUTHORIZED.json"
P198_AUTH_SEAL_ATTESTATION = P198_REQUALIFICATION_ROOT / "training_authorization_seal_attestation.json"
P198_TRAINING_AUTH_REVERSE_FILES = tuple(dict.fromkeys(
    p198_closeout_paths(P198_SOURCE_PATHS)
    + [
        str(P198_TEST_ATTESTATION.relative_to(REPO_ROOT)),
        str(P198_TEST_LOG.relative_to(REPO_ROOT)),
        str(P198_GATE_D_PREFLIGHT.relative_to(REPO_ROOT)),
        str(P198_GATE_D_PREFLIGHT_LOG.relative_to(REPO_ROOT)),
        str(P198_TRAINING_AUTHORIZATION.relative_to(REPO_ROOT)),
        str(P198_TRAINING_AUTH_BINDING.relative_to(REPO_ROOT)),
        str(P198_AUTH_SEAL_ATTESTATION.relative_to(REPO_ROOT)),
        str(AUTHORIZATION.relative_to(REPO_ROOT)),
        str(EXECUTION_BINDING.relative_to(REPO_ROOT)),
    ]
))
GITHUB_REVERSE_FILE_SETS.update({
    "protocol198-closeout": tuple(REPO_ROOT / path for path in p198_closeout_paths(P198_SOURCE_PATHS)),
    "protocol198-training-authorization": tuple(REPO_ROOT / path for path in P198_TRAINING_AUTH_REVERSE_FILES),
})
GITHUB_REVERSE_RECORDS.update({
    "protocol198-closeout": P198_CLOSEOUT_REVERSE_VERIFICATION,
    "protocol198-training-authorization": P198_TRAINING_AUTH_REVERSE_VERIFICATION,
})
GITHUB_REVERSE_STATUSES.update({
    "protocol198-closeout": "R3_PROTOCOL198_CLOSEOUT_GITHUB_REVERSE_VERIFIED",
    "protocol198-training-authorization": "R3_PROTOCOL198_TRAINING_AUTH_GITHUB_REVERSE_VERIFIED",
})
GITHUB_REVERSE_PROTOCOLS = {
    stage: ("Protocol198" if stage.startswith("protocol198-") else "Protocol197")
    for stage in GITHUB_REVERSE_STATUSES
}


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


def repo_relative_regular_file(path: Path) -> str:
    """Return a safe repository-relative path, rejecting symlinks/outside roots."""
    path = Path(path)
    if path.is_symlink() or not path.is_file():
        raise RuntimeError(f"GitHub evidence path must be a regular file: {path}")
    resolved_root = REPO_ROOT.resolve()
    resolved = path.resolve(strict=True)
    if resolved_root not in resolved.parents:
        raise RuntimeError(f"GitHub evidence path escapes repository root: {path}")
    cursor = path.parent
    while cursor != REPO_ROOT and cursor != cursor.parent:
        if cursor.is_symlink():
            raise RuntimeError(f"GitHub evidence parent is a symlink: {path}")
        cursor = cursor.parent
    try:
        return path.relative_to(REPO_ROOT).as_posix()
    except ValueError as exc:
        raise RuntimeError(f"GitHub evidence path is not repository-relative: {path}") from exc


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


def write_new_bytes(path: Path, raw: bytes, *, mode: int = 0o644) -> None:
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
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


def materialize_exact_bytes(path: Path, raw: bytes, *, mode: int = 0o644) -> bool:
    """Create once, or accept only an already-present byte-identical pre-claim artifact."""

    path = Path(path)
    if path.is_symlink() or path.parent.is_symlink():
        raise RuntimeError(f"Protocol197 materialization path is a symlink: {path}")
    if path.exists():
        if not path.is_file() or path.read_bytes() != raw:
            raise RuntimeError(f"Protocol197 existing pre-claim artifact is not byte-identical: {path}")
        return False
    write_new_bytes(path, raw, mode=mode)
    return True


def require_absent(*paths: Path) -> None:
    present = [str(path) for path in paths if path.exists() or path.is_symlink()]
    if present:
        raise FileExistsError(f"Protocol197 one-shot paths must remain absent: {present}")


def git_bytes_at(revision: str, relative_path: str) -> bytes:
    if Path(relative_path).is_absolute() or ".." in Path(relative_path).parts:
        raise RuntimeError("Git evidence path must be repository-relative and traversal-free")
    result = subprocess.run(
        ["git", "show", f"{revision}:{relative_path}"],
        cwd=REPO_ROOT,
        capture_output=True,
        check=False,
    )
    if result.returncode != 0:
        raise RuntimeError(f"Git evidence blob is absent at {revision}:{relative_path}")
    return result.stdout


def verify_git_ancestor(ancestor: str, descendant: str) -> None:
    result = subprocess.run(
        ["git", "merge-base", "--is-ancestor", ancestor, descendant],
        cwd=REPO_ROOT,
        capture_output=True,
        check=False,
    )
    if result.returncode != 0:
        raise RuntimeError(f"GitHub reverse-verification commit is not in checked-out history: {ancestor}")


def validate_github_reverse_verification(stage: str) -> dict[str, Any]:
    """Validate a GitHub reverse-fetch receipt against the checked-out Git tree."""

    if stage not in GITHUB_REVERSE_FILE_SETS:
        raise ValueError(f"unknown Protocol197 reverse-verification stage: {stage}")
    record_path = GITHUB_REVERSE_RECORDS[stage]
    record = read_json(record_path)
    expected_paths = [repo_relative_regular_file(path) for path in GITHUB_REVERSE_FILE_SETS[stage]]
    if (
        record.get("status") != GITHUB_REVERSE_STATUSES[stage]
        or record.get("protocol") != GITHUB_REVERSE_PROTOCOLS[stage]
        or record.get("repository") != GITHUB_REPOSITORY_URL
        or record.get("branch") != GITHUB_BRANCH
        or record.get("remote_ref") != GITHUB_REMOTE_REF
        or record.get("file_paths") != expected_paths
        or record.get("verification_method")
        != "fetch GitHub branch; compare every listed git blob byte-for-byte with local evidence"
    ):
        raise RuntimeError(f"Protocol197 {stage} GitHub reverse-verification identity mismatch")
    verified_commit = record.get("verified_commit")
    if not isinstance(verified_commit, str) or len(verified_commit) != 40:
        raise RuntimeError(f"Protocol197 {stage} reverse-verification lacks an exact GitHub commit")
    head = subprocess.run(
        ["git", "rev-parse", "HEAD"], cwd=REPO_ROOT, capture_output=True, text=True, check=True
    ).stdout.strip()
    branch = subprocess.run(
        ["git", "branch", "--show-current"], cwd=REPO_ROOT, capture_output=True, text=True, check=True
    ).stdout.strip()
    if branch != GITHUB_BRANCH:
        raise RuntimeError(f"Protocol197 reverse verification requires {GITHUB_BRANCH}, got {branch}")
    verify_git_ancestor(verified_commit, head)
    observed_hashes: dict[str, str] = {}
    recorded_hashes = record.get("file_sha256")
    if not isinstance(recorded_hashes, dict) or set(recorded_hashes) != set(expected_paths):
        raise RuntimeError(f"Protocol197 {stage} reverse-verification file inventory mismatch")
    for path_string in expected_paths:
        local_path = REPO_ROOT / path_string
        if local_path.is_symlink() or not local_path.is_file():
            raise RuntimeError(f"Protocol197 reverse-verified evidence is missing/unsafe: {path_string}")
        local_bytes = local_path.read_bytes()
        remote_verified_bytes = git_bytes_at(verified_commit, path_string)
        head_bytes = git_bytes_at("HEAD", path_string)
        local_hash = sha_bytes(local_bytes)
        if (
            recorded_hashes.get(path_string) != local_hash
            or remote_verified_bytes != local_bytes
            or head_bytes != local_bytes
        ):
            raise RuntimeError(f"Protocol197 {stage} GitHub reverse-verification byte mismatch: {path_string}")
        observed_hashes[path_string] = local_hash
    record_path_string = repo_relative_regular_file(record_path)
    if git_bytes_at("HEAD", record_path_string) != record_path.read_bytes():
        raise RuntimeError(f"Protocol197 {stage} verification receipt is not present in checked-out Git HEAD")
    if SOURCE_QUALIFICATION.is_file():
        qualification = read_json(SOURCE_QUALIFICATION)
        source_commit = qualification.get("source_commit")
        if isinstance(source_commit, str):
            verify_git_ancestor(source_commit, verified_commit)
    return {
        "stage": stage,
        "verified_commit": verified_commit,
        "current_head": head,
        "file_sha256": observed_hashes,
        "record_sha256": sha_file(record_path),
    }


def create_github_reverse_verification(stage: str) -> dict[str, Any]:
    """Fetch the GitHub research ref, compare exact evidence blobs, and write a receipt."""

    if stage not in GITHUB_REVERSE_FILE_SETS:
        raise ValueError(f"unknown Protocol197 reverse-verification stage: {stage}")
    record_path = GITHUB_REVERSE_RECORDS[stage]
    require_absent(record_path)
    origin = subprocess.run(
        ["git", "remote", "get-url", "origin"], cwd=REPO_ROOT,
        capture_output=True, text=True, check=True,
    ).stdout.strip()
    if origin != GITHUB_REPOSITORY_URL:
        raise RuntimeError(f"Protocol197 reverse verification requires the GitHub remote, got {origin}")
    fetch = subprocess.run(
        ["git", "fetch", "--no-tags", "origin", f"refs/heads/{GITHUB_BRANCH}:{GITHUB_REMOTE_REF}"],
        cwd=REPO_ROOT, capture_output=True, text=True, timeout=180, check=False,
    )
    if fetch.returncode != 0:
        raise RuntimeError("GitHub research-branch fetch failed; no reverse-verification receipt written")
    remote_head = subprocess.run(
        ["git", "rev-parse", GITHUB_REMOTE_REF], cwd=REPO_ROOT,
        capture_output=True, text=True, check=True,
    ).stdout.strip()
    local_head = subprocess.run(
        ["git", "rev-parse", "HEAD"], cwd=REPO_ROOT,
        capture_output=True, text=True, check=True,
    ).stdout.strip()
    branch = subprocess.run(
        ["git", "branch", "--show-current"], cwd=REPO_ROOT,
        capture_output=True, text=True, check=True,
    ).stdout.strip()
    if branch != GITHUB_BRANCH:
        raise RuntimeError(f"Protocol197 reverse verification requires {GITHUB_BRANCH}, got {branch}")
    verify_git_ancestor(local_head, remote_head)
    file_hashes: dict[str, str] = {}
    for path in GITHUB_REVERSE_FILE_SETS[stage]:
        if path.is_symlink() or not path.is_file():
            raise RuntimeError(f"Protocol197 reverse-verification input missing/unsafe: {path}")
        path_string = repo_relative_regular_file(path)
        local_bytes = path.read_bytes()
        if git_bytes_at(GITHUB_REMOTE_REF, path_string) != local_bytes:
            raise RuntimeError(f"GitHub reverse-fetch bytes differ from local evidence: {path_string}")
        file_hashes[path_string] = sha_bytes(local_bytes)
    record = {
        "status": GITHUB_REVERSE_STATUSES[stage],
        "protocol": GITHUB_REVERSE_PROTOCOLS[stage],
        "stage": stage,
        "repository": GITHUB_REPOSITORY_URL,
        "branch": GITHUB_BRANCH,
        "remote_ref": GITHUB_REMOTE_REF,
        "verified_commit": remote_head,
        "local_head_at_verification": local_head,
        "file_paths": [repo_relative_regular_file(path) for path in GITHUB_REVERSE_FILE_SETS[stage]],
        "file_sha256": file_hashes,
        "verification_method": "fetch GitHub branch; compare every listed git blob byte-for-byte with local evidence",
        "fetch_stdout": fetch.stdout.strip(),
        "created_utc": utc_now(),
    }
    write_new_json(record_path, record)
    return record


def confirm_github_reverse_verification_commit(stage: str) -> dict[str, Any]:
    """After the receipt itself is committed, fetch again and verify its GitHub blob."""

    if stage not in GITHUB_REVERSE_RECORDS:
        raise ValueError(f"unknown Protocol197 reverse-verification stage: {stage}")
    origin = subprocess.run(
        ["git", "remote", "get-url", "origin"], cwd=REPO_ROOT,
        capture_output=True, text=True, check=True,
    ).stdout.strip()
    if origin != GITHUB_REPOSITORY_URL:
        raise RuntimeError(f"Protocol197 reverse verification requires the GitHub remote, got {origin}")
    branch = subprocess.run(
        ["git", "branch", "--show-current"], cwd=REPO_ROOT,
        capture_output=True, text=True, check=True,
    ).stdout.strip()
    if branch != GITHUB_BRANCH:
        raise RuntimeError(f"Protocol197 receipt verification requires {GITHUB_BRANCH}, got {branch}")
    fetch = subprocess.run(
        ["git", "fetch", "--no-tags", "origin", f"refs/heads/{GITHUB_BRANCH}:{GITHUB_REMOTE_REF}"],
        cwd=REPO_ROOT, capture_output=True, text=True, timeout=180, check=False,
    )
    if fetch.returncode != 0:
        raise RuntimeError("GitHub receipt fetch failed")
    remote_head = subprocess.run(
        ["git", "rev-parse", GITHUB_REMOTE_REF], cwd=REPO_ROOT,
        capture_output=True, text=True, check=True,
    ).stdout.strip()
    local_head = subprocess.run(
        ["git", "rev-parse", "HEAD"], cwd=REPO_ROOT,
        capture_output=True, text=True, check=True,
    ).stdout.strip()
    verify_git_ancestor(local_head, remote_head)
    path = GITHUB_REVERSE_RECORDS[stage]
    path_string = str(path.relative_to(REPO_ROOT))
    local_bytes = path.read_bytes()
    remote_bytes = git_bytes_at(GITHUB_REMOTE_REF, path_string)
    if remote_bytes != local_bytes:
        raise RuntimeError("GitHub reverse-verification receipt differs from its exact local bytes")
    prior = read_json(path)
    verify_git_ancestor(prior["verified_commit"], remote_head)
    for evidence_path, expected_hash in prior["file_sha256"].items():
        if sha_bytes(git_bytes_at(GITHUB_REMOTE_REF, evidence_path)) != expected_hash:
            raise RuntimeError(f"GitHub evidence changed after receipt: {evidence_path}")
    return {
        "status": "R3_PROTOCOL197_REVERSE_VERIFICATION_RECEIPT_CONFIRMED",
        "stage": stage,
        "github_head": remote_head,
        "local_head": local_head,
        "receipt_path": path_string,
        "receipt_sha256": sha_bytes(local_bytes),
        "verified_commit": prior["verified_commit"],
    }


def require_expected_host_audit(audit: dict[str, Any]) -> None:
    if audit.get("host") != EXPECTED_HOST or audit.get("gpu_idle") is not True:
        raise RuntimeError(f"Protocol197 requires an idle audited host {EXPECTED_HOST}: {audit}")
    if int(audit.get("disk_projected_free_bytes", -1)) < DISK_GUARD:
        raise RuntimeError(f"Protocol197 1.1 TB disk guard failed: {audit}")
    if audit.get("related_processes"):
        raise RuntimeError(f"Protocol197 related process audit is not empty: {audit}")
    gpus = audit.get("gpus")
    if not isinstance(gpus, list) or len(gpus) != 8 or sorted(item.get("index", -1) for item in gpus) != list(range(8)) or any(
        item.get("memory_used_mib") != 0 or item.get("utilization_percent", DISK_GUARD) > 5
        for item in gpus
    ):
        raise RuntimeError(f"Protocol197 requires 8 idle RTX4090 devices: {audit}")


def verify_model_inventory_on_disk(trainer: Any) -> list[dict[str, Any]]:
    inventory_path = trainer.MODEL_INVENTORY
    if inventory_path.is_symlink() or not inventory_path.is_file():
        raise RuntimeError("frozen Qwen3-8B model inventory is missing or unsafe")
    inventory_sha = sha_file(inventory_path)
    if inventory_sha != EXPECTED_MODEL_INVENTORY:
        raise RuntimeError(f"frozen Qwen3-8B inventory hash mismatch: {inventory_sha}")
    inventory = read_json(inventory_path)
    files = inventory.get("files")
    if not isinstance(files, list) or not files:
        raise RuntimeError("frozen Qwen3-8B inventory has no file rows")
    model_root = Path(trainer.MODEL_DIR)
    if model_root.is_symlink() or not model_root.is_dir():
        raise RuntimeError("frozen Qwen3-8B model root is missing or unsafe")
    observed: list[dict[str, Any]] = []
    seen: set[str] = set()
    for item in files:
        rel = item.get("path")
        if not isinstance(rel, str) or not rel or Path(rel).is_absolute() or ".." in Path(rel).parts:
            raise RuntimeError(f"unsafe path in frozen model inventory: {rel!r}")
        if rel in seen:
            raise RuntimeError(f"duplicate model inventory path: {rel}")
        seen.add(rel)
        path = model_root / rel
        if path.is_symlink() or not path.is_file():
            raise RuntimeError(f"frozen model file missing or symlinked: {rel}")
        size = path.stat().st_size
        digest = sha_file(path)
        if size != int(item.get("bytes", -1)) or digest != item.get("sha256"):
            raise RuntimeError(f"frozen model file inventory mismatch: {rel}")
        observed.append({"path": rel, "bytes": size, "sha256": digest})
    if not any(row["path"].endswith(".safetensors") for row in observed):
        raise RuntimeError("frozen model inventory has no safetensors weight files")
    if not any(row["path"] == "config.json" for row in observed):
        raise RuntimeError("frozen model inventory has no exact Qwen3 config.json")
    return observed


def verify_protocol193_closed_evidence() -> dict[str, str]:
    status_root = R3_ROOT / "status_protocol193_20261007"
    run_root = R3_ROOT / "runs/sft_protocol193_selected19_seed17_3epoch"
    endpoint_root = R3_ROOT / "runs/endpoint_sft_protocol193_u15_seed17_eval40"
    paths = {
        "claim": status_root / "r3_sft_protocol193_training_seed17.claim.json",
        "run_started": run_root / "RUN_STARTED.json",
        "failure_log": status_root / "r3_sft_protocol193_training_seed17.stdout_stderr.log",
    }
    if endpoint_root.exists() or endpoint_root.is_symlink():
        raise RuntimeError("closed Protocol193 endpoint root must remain absent")
    observed: dict[str, str] = {}
    for key, path in paths.items():
        if path.is_symlink() or not path.is_file():
            raise RuntimeError(f"immutable Protocol193 evidence missing or unsafe: {key}")
        observed[key] = sha_file(path)
    if observed != PROTOCOL193_IMMUTABLE_SHA256:
        raise RuntimeError(f"immutable Protocol193 evidence changed: {observed}")
    return observed


def verify_protocol194_closed_evidence() -> dict[str, str]:
    """Verify the immutable P194 claim remains at its pre-dispatch hard stop."""

    status_root = R3_ROOT / "status_protocol194_20261007"
    gate_root = status_root / "gate_e_model_load_only"
    training_root = R3_ROOT / "runs/sft_protocol194_selected19_seed17_3epoch"
    endpoint_root = R3_ROOT / "runs/endpoint_sft_protocol194_u15_seed17_eval40"
    if any(path.exists() or path.is_symlink() for path in (training_root, endpoint_root)):
        raise RuntimeError("closed Protocol194 training/endpoint roots must remain absent")
    if status_root.is_symlink() or not status_root.is_dir() or gate_root.is_symlink() or not gate_root.is_dir():
        raise RuntimeError("immutable Protocol194 Gate E evidence root is missing or unsafe")
    if {path.name for path in status_root.iterdir()} != {"gate_e_model_load_only"}:
        raise RuntimeError("Protocol194 status root acquired unexpected dispatch/run evidence")
    expected_names = {
        "r3_sft_protocol194_gate_e_load_only.claim.json",
        "r3_sft_protocol194_gate_e_load_only.claim_attestation.json",
    }
    entries = list(gate_root.iterdir())
    if {path.name for path in entries} != expected_names or any(path.is_symlink() for path in entries):
        raise RuntimeError("Protocol194 must remain at the pre-dispatch hard stop")
    claim_path = gate_root / "r3_sft_protocol194_gate_e_load_only.claim.json"
    attestation_path = gate_root / "r3_sft_protocol194_gate_e_load_only.claim_attestation.json"
    observed = {
        "gate_e_claim": sha_file(claim_path),
        "gate_e_claim_attestation": sha_file(attestation_path),
    }
    if observed != PROTOCOL194_IMMUTABLE_SHA256:
        raise RuntimeError(f"immutable Protocol194 Gate E evidence changed: {observed}")
    claim = read_json(claim_path)
    attestation = read_json(attestation_path)
    if (
        claim.get("protocol") != "Protocol194"
        or claim.get("stage") != "gate-e-load-only"
        or claim.get("retry_permitted") is not False
        or claim.get("resume_permitted") is not False
        or attestation.get("status") != "R3_PROTOCOL194_GATE_E_LOAD_ONLY_DISPATCH_CLAIMED"
        or attestation.get("claim_sha256") != observed["gate_e_claim"]
    ):
        raise RuntimeError("Protocol194 immutable claim identity/status changed")
    return observed


def verify_source_commit_files(
    source_commit: str,
    source_hashes: dict[str, str],
    source_paths: dict[str, str] | None = None,
) -> None:
    for name, relative_path in (source_paths or SOURCE_PATHS).items():
        expected = source_hashes.get(name)
        if not isinstance(expected, str) or len(expected) != 64:
            raise RuntimeError(f"source qualification lacks a SHA256 for {name}")
        current = sha_file(REPO_ROOT / relative_path)
        if current != expected:
            raise RuntimeError(f"working-tree source hash differs from qualification: {name}")
        result = subprocess.run(
            ["git", "show", f"{source_commit}:{relative_path}"],
            cwd=REPO_ROOT,
            check=True,
            capture_output=True,
        )
        if sha_bytes(result.stdout) != expected:
            raise RuntimeError(f"sealed Git source blob differs from qualification: {name}")


def require_gate_b_c_source_bindings(
    gate_b: dict[str, Any], gate_c: dict[str, Any], source_hashes: dict[str, str]
) -> None:
    expected_gate_b = {
        "scripts/r3_protocol197_batch_padding_rehearsal.py": source_hashes["rehearsal"],
        "src/terminal_rlsd/r3_distributed_batch.py": source_hashes["distributed_batch"],
        "src/terminal_rlsd/r3_sft.py": source_hashes["serializer"],
        "src/terminal_rlsd/provenance.py": source_hashes["provenance_validator"],
    }
    expected_gate_c = {
        "audit_script": source_hashes["meta_wrap_audit"],
        "fsdp_wrap_policy": source_hashes["fsdp_wrap_policy"],
    }
    if gate_b.get("source_sha256") != expected_gate_b:
        raise RuntimeError("Protocol197 Gate B did not bind the exact rehearsal/gradient sources")
    if gate_c.get("source_sha256") != expected_gate_c:
        raise RuntimeError("Protocol197 Gate C did not bind the exact meta-audit/wrap sources")


def parse_command_json(stdout: str, *, gate_name: str) -> dict[str, Any]:
    """Parse the final JSON object emitted by a pinned model-free gate command."""

    for line in reversed(stdout.splitlines()):
        candidate = line.strip()
        if not candidate.startswith("{"):
            continue
        try:
            value = json.loads(candidate)
        except json.JSONDecodeError:
            continue
        if isinstance(value, dict):
            return value
    raise RuntimeError(f"Protocol197 {gate_name} emitted no standalone JSON object")


def validate_gate_b_rehearsal_result(result: dict[str, Any]) -> None:
    expected_slots = list(range(4)) + [None] * 4
    ranks = result.get("ranks")
    if (
        result.get("status") != "R3_PROTOCOL197_8RANK_GLOBAL_BATCH4_GLOO_REHEARSAL_PASS"
        or result.get("backend") != "gloo"
        or result.get("cuda_initialized") is not False
        or result.get("world_size") != 8
        or result.get("effective_global_batch") != 4
        or result.get("active_rows") != 4
        or result.get("zero_loss_rows") != 4
        or result.get("total_active_tokens") != 8
        or result.get("maximum_gradient_error") != 0.0
        or result.get("maximum_update_error") != 0.0
        or not isinstance(ranks, list)
        or len(ranks) != 8
    ):
        raise RuntimeError("Protocol197 Gate B CPU/Gloo rehearsal summary violates its frozen contract")
    if [row.get("row_index") for row in ranks] != expected_slots:
        raise RuntimeError("Protocol197 Gate B rank row/padding schedule is not exact")
    if [row.get("rank") for row in ranks] != list(range(8)):
        raise RuntimeError("Protocol197 Gate B rank records are incomplete or unordered")
    if any(row.get("zero_loss_padding") is not (index >= 4) for index, row in enumerate(ranks)):
        raise RuntimeError("Protocol197 Gate B padding is not explicit on ranks 4-7")
    if any(row.get("gradient_error") != 0.0 or row.get("update_error") != 0.0 for row in ranks):
        raise RuntimeError("Protocol197 Gate B per-rank mathematical parity check failed")
    if [row.get("local_active_tokens") for row in ranks] != [2, 1, 3, 2, 0, 0, 0, 0]:
        raise RuntimeError("Protocol197 Gate B rank-local active-token schedule changed")
    if [row.get("zero_loss_padding") for row in ranks] != [False] * 4 + [True] * 4:
        raise RuntimeError("Protocol197 Gate B rank-local zero-loss mask changed")
    for counter in (
        "target_model_loads", "target_model_forwards", "generation_requests",
        "target_optimizer_updates", "endpoint_trajectories",
    ):
        if result.get(counter) != 0:
            raise RuntimeError(f"Protocol197 Gate B unexpectedly recorded {counter}")


def validate_gate_c_meta_audit_result(result: dict[str, Any], source_hashes: dict[str, str]) -> None:
    expected_bindings = {
        "audit_script": source_hashes["meta_wrap_audit"],
        "fsdp_wrap_policy": source_hashes["fsdp_wrap_policy"],
    }
    if (
        result.get("status") != "R3_PROTOCOL197_QWEN3_META_WRAP_TREE_AUDIT_PASS"
        or result.get("source_sha256") != expected_bindings
        or result.get("model_config_sha256") != "f7c4eadfbbf522470667b797a3c89be2524832d2d599797248dc304fff447c30"
        or result.get("checkpoint_weights_read") is not False
        or result.get("cuda_initialized") is not False
        or result.get("all_parameters_meta") is not True
        or result.get("selected_wrap_class_counts") != {"Qwen3Attention": 36, "Qwen3MLP": 36}
    ):
        raise RuntimeError("Protocol197 Gate C meta-only audit violates its frozen model/config/wrap contract")
    counters = result.get("counters")
    if not isinstance(counters, dict):
        raise RuntimeError("Protocol197 Gate C audit lacks its model-free counter ledger")
    if any(counters.get(name) != 0 for name in (
        "weight_loads", "model_forwards", "generation_requests", "optimizer_construction",
        "optimizer_updates", "endpoint_trajectories", "critic_calls", "teacher_forwards",
    )):
        raise RuntimeError("Protocol197 Gate C recorded forbidden model/runtime activity")


def preserve_gate_failure_output(gate: str, raw_output: bytes) -> Path:
    """Retain failed pre-model gate output under a unique, non-overwriting name."""

    attempts = GATE_B_EVIDENCE.parent / "gate_attempts"
    stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%S%fZ")
    path = attempts / f"{gate.lower()}_failed_{stamp}.txt"
    write_new_bytes(path, raw_output)
    return path


def captured_output_bytes(value: str | bytes | None) -> bytes:
    if value is None:
        return b""
    return value if isinstance(value, bytes) else value.encode("utf-8", "replace")


def _gate_command_environment() -> tuple[dict[str, str], dict[str, str]]:
    env = safe_job_environment()
    # These are source/config sizing gates. Hide CUDA devices in the child so
    # an accidental CUDA request cannot initialize or contend for the GPUs.
    env["CUDA_VISIBLE_DEVICES"] = ""
    contract = {
        "CUDA_VISIBLE_DEVICES": "",
        "PYTHONPATH": env["PYTHONPATH"],
        "PYTHONUNBUFFERED": env["PYTHONUNBUFFERED"],
        "PYTORCH_CUDA_ALLOC_CONF": env["PYTORCH_CUDA_ALLOC_CONF"],
    }
    return env, contract


def gate_b_command() -> list[str]:
    return [
        PYTHON, "-m", "torch.distributed.run", "--standalone", "--nnodes=1",
        "--nproc_per_node=8", str(REPO_ROOT / SOURCE_PATHS["rehearsal"]),
    ]


def gate_c_command() -> list[str]:
    return [PYTHON, str(REPO_ROOT / SOURCE_PATHS["meta_wrap_audit"])]


def _gate_source_context() -> tuple[Any, str, dict[str, str], dict[str, Any]]:
    require_model_free_imports()
    if os.uname().nodename != EXPECTED_HOST:
        raise RuntimeError(f"Protocol197 Gate B/C must run on {EXPECTED_HOST}")
    trainer, _, _ = import_runtime_modules()
    if {"torch", "ray", "transformers", "vllm"}.intersection(sys.modules):
        raise RuntimeError("Protocol197 Gate B/C parent imported model/runtime modules")
    source_hashes = trainer.execution_source_hashes()
    if set(source_hashes) != set(SOURCE_PATHS):
        raise RuntimeError("Protocol197 Gate B/C source inventory is incomplete")
    head = subprocess.run(
        ["git", "rev-parse", "HEAD"], cwd=REPO_ROOT, check=True, capture_output=True, text=True
    ).stdout.strip()
    verify_source_commit_files(head, source_hashes)
    return trainer, head, source_hashes, trainer.runtime_identity()


def run_gate_b_cpu_gloo_rehearsal() -> dict[str, Any]:
    """Run and durably attest the real eight-process CPU/Gloo rehearsal."""

    require_absent(GATE_B_EVIDENCE, GATE_B_TEST_LOG)
    trainer, head, source_hashes, runtime = _gate_source_context()
    env, env_contract = _gate_command_environment()
    command = gate_b_command()
    try:
        result = subprocess.run(
            command, cwd=REPO_ROOT, env=env, capture_output=True, text=True,
            timeout=900, check=False,
        )
    except subprocess.TimeoutExpired as exc:
        output = captured_output_bytes(exc.stdout) + captured_output_bytes(exc.stderr)
        failure_path = preserve_gate_failure_output("gate_b", output)
        raise RuntimeError(f"Protocol197 Gate B timed out; output preserved at {failure_path}") from exc
    raw_output = (result.stdout + result.stderr).encode("utf-8")
    if result.returncode != 0:
        failure_path = preserve_gate_failure_output("gate_b", raw_output)
        raise RuntimeError(
            f"Protocol197 Gate B CPU/Gloo command exited {result.returncode}; output preserved at {failure_path}; "
            f"preserve stdout/stderr from this execution before any repair: {raw_output[-6000:].decode('utf-8', 'replace')}"
        )
    try:
        observed = parse_command_json(result.stdout, gate_name="Gate B")
        validate_gate_b_rehearsal_result(observed)
    except Exception:
        preserve_gate_failure_output("gate_b", raw_output)
        raise
    if trainer.execution_source_hashes() != source_hashes:
        raise RuntimeError("Protocol197 Gate B source bytes changed during the rehearsal")
    evidence = {
        "status": "R3_PROTOCOL197_8RANK_GLOBAL_BATCH4_GLOO_REHEARSAL_PASS",
        "protocol": "Protocol197",
        "source_commit": head,
        "source_sha256": {
            "scripts/r3_protocol197_batch_padding_rehearsal.py": source_hashes["rehearsal"],
            "src/terminal_rlsd/r3_distributed_batch.py": source_hashes["distributed_batch"],
            "src/terminal_rlsd/r3_sft.py": source_hashes["serializer"],
            "src/terminal_rlsd/provenance.py": source_hashes["provenance_validator"],
        },
        "created_utc": utc_now(),
        "host": os.uname().nodename,
        "python_executable": PYTHON,
        "runtime_identity": runtime,
        "command": command,
        "environment_contract": env_contract,
        "execution": {
            "backend": observed["backend"],
            "world_size": observed["world_size"],
            "cuda_initialized": observed["cuda_initialized"],
            "effective_global_batch": observed["effective_global_batch"],
            "active_rows": observed["active_rows"],
            "zero_loss_rows": observed["zero_loss_rows"],
            "total_active_tokens": observed["total_active_tokens"],
        },
        "maximum_gradient_error": observed["maximum_gradient_error"],
        "maximum_update_error": observed["maximum_update_error"],
        "counters": {
            name: observed[name]
            for name in (
                "target_model_loads", "target_model_forwards", "generation_requests",
                "target_optimizer_updates", "endpoint_trajectories",
            )
        },
        "ranks": observed["ranks"],
        "raw_output_sha256": sha_bytes(raw_output),
    }
    write_new_bytes(GATE_B_TEST_LOG, raw_output)
    write_new_json(GATE_B_EVIDENCE, evidence)
    require_model_free_imports()
    return evidence


def run_gate_c_qwen3_meta_audit() -> dict[str, Any]:
    """Run the exact pinned-runtime Qwen3 meta-device wrap audit, never loading weights."""

    require_absent(GATE_C_EVIDENCE, GATE_C_TEST_LOG)
    trainer, head, source_hashes, runtime = _gate_source_context()
    env, env_contract = _gate_command_environment()
    command = gate_c_command()
    try:
        result = subprocess.run(
            command, cwd=REPO_ROOT, env=env, capture_output=True, text=True,
            timeout=900, check=False,
        )
    except subprocess.TimeoutExpired as exc:
        output = captured_output_bytes(exc.stdout) + captured_output_bytes(exc.stderr)
        failure_path = preserve_gate_failure_output("gate_c", output)
        raise RuntimeError(f"Protocol197 Gate C timed out; output preserved at {failure_path}") from exc
    raw_output = (result.stdout + result.stderr).encode("utf-8")
    if result.returncode != 0:
        failure_path = preserve_gate_failure_output("gate_c", raw_output)
        raise RuntimeError(
            f"Protocol197 Gate C meta audit exited {result.returncode}; output preserved at {failure_path}; "
            f"preserve stdout/stderr from this execution before any repair: {raw_output[-6000:].decode('utf-8', 'replace')}"
        )
    try:
        observed = parse_command_json(result.stdout, gate_name="Gate C")
        validate_gate_c_meta_audit_result(observed, source_hashes)
    except Exception:
        preserve_gate_failure_output("gate_c", raw_output)
        raise
    if trainer.execution_source_hashes() != source_hashes:
        raise RuntimeError("Protocol197 Gate C source bytes changed during the meta audit")
    evidence = {
        **observed,
        "protocol": "Protocol197",
        "source_commit": head,
        "created_utc": utc_now(),
        "host": os.uname().nodename,
        "python_executable": PYTHON,
        "runtime_identity": runtime,
        "command": command,
        "environment_contract": env_contract,
        "raw_output_sha256": sha_bytes(raw_output),
    }
    write_new_bytes(GATE_C_TEST_LOG, raw_output)
    write_new_json(GATE_C_EVIDENCE, evidence)
    require_model_free_imports()
    return evidence


def verify_gate_b_c_execution_records(
    gate_b: dict[str, Any],
    raw_gate_b: dict[str, Any],
    gate_c: dict[str, Any],
    raw_gate_c: dict[str, Any],
    *,
    source_commit: str,
    runtime_identity: dict[str, Any],
) -> None:
    """Cross-check sealed gate records against the exact captured command output."""

    validate_gate_b_rehearsal_result(raw_gate_b)
    validate_gate_c_meta_audit_result(raw_gate_c, {
        "meta_wrap_audit": gate_c.get("source_sha256", {}).get("audit_script"),
        "fsdp_wrap_policy": gate_c.get("source_sha256", {}).get("fsdp_wrap_policy"),
    })
    if (
        gate_b.get("source_commit") != source_commit
        or gate_c.get("source_commit") != source_commit
        or gate_b.get("host") != EXPECTED_HOST
        or gate_c.get("host") != EXPECTED_HOST
        or gate_b.get("runtime_identity") != runtime_identity
        or gate_c.get("runtime_identity") != runtime_identity
        or gate_b.get("command") != gate_b_command()
        or gate_c.get("command") != gate_c_command()
        or gate_b.get("environment_contract", {}).get("CUDA_VISIBLE_DEVICES") != ""
        or gate_c.get("environment_contract", {}).get("CUDA_VISIBLE_DEVICES") != ""
        or gate_b.get("execution") != {
            "backend": raw_gate_b.get("backend"),
            "world_size": raw_gate_b.get("world_size"),
            "cuda_initialized": raw_gate_b.get("cuda_initialized"),
            "effective_global_batch": raw_gate_b.get("effective_global_batch"),
            "active_rows": raw_gate_b.get("active_rows"),
            "zero_loss_rows": raw_gate_b.get("zero_loss_rows"),
            "total_active_tokens": raw_gate_b.get("total_active_tokens"),
        }
        or gate_b.get("ranks") != raw_gate_b.get("ranks")
        or gate_b.get("counters") != {
            name: raw_gate_b.get(name)
            for name in (
                "target_model_loads", "target_model_forwards", "generation_requests",
                "target_optimizer_updates", "endpoint_trajectories",
            )
        }
        or any(gate_c.get(key) != value for key, value in raw_gate_c.items())
    ):
        raise RuntimeError("Protocol197 Gate B/C sealed records differ from their exact raw execution output")


def parse_unittest_summary(output: str, returncode: int) -> tuple[int, int]:
    import re

    match = re.search(r"^Ran ([0-9]+) tests? in [^\r\n]+$", output, flags=re.MULTILINE)
    summary = re.search(r"^OK(?: \(skipped=([0-9]+)\))?$", output, flags=re.MULTILINE)
    if returncode != 0 or match is None or summary is None or "FAILED" in output:
        raise RuntimeError("Protocol197 exact-source unittest suite did not produce a clean PASS")
    return int(match.group(1)), int(summary.group(1) or 0)


def validate_supervisor_selftest_result(record: dict[str, Any]) -> list[dict[str, Any]]:
    expected_cases = {"success", "nonzero", "disconnect_reconnect", "accepted_then_ack_lost"}
    cases = record.get("cases")
    if (
        record.get("status") != "R3_PROTOCOL197_TMUX_SUPERVISOR_SELFTEST_PASS"
        or not isinstance(cases, list)
        or {item.get("case") for item in cases if isinstance(item, dict)} != expected_cases
        or len(cases) != len(expected_cases)
        or record.get("training_or_model_activity") != 0
    ):
        raise RuntimeError("Protocol197 tmux supervisor self-test case/status/counter contract failed")
    for item in cases:
        if not isinstance(item, dict) or item.get("one_execution_only") is not True:
            raise RuntimeError("Protocol197 tmux supervisor did not prove one execution per case")
        if item["case"] == "accepted_then_ack_lost":
            if (
                item.get("ack_loss_after_server_acceptance") is not True
                or item.get("duplicate_rejected_before_tmux") is not True
                or item.get("tmux_new_session_invocations") != 1
            ):
                raise RuntimeError("Protocol197 accepted/ack-lost case did not prove pre-tmux duplicate rejection")
        elif item.get("duplicate_dispatch_rejected") is not True:
            raise RuntimeError("Protocol197 tmux supervisor did not reject a duplicate dispatch")
    return cases


def run_gate_d_exact_source_tests() -> dict[str, Any]:
    require_model_free_imports()
    if GATE_D_TEST_EVIDENCE.exists() or GATE_D_TEST_LOG.exists() or GATE_D_TORCHRUN_PROBE_ROOT.exists():
        raise FileExistsError("Protocol197 Gate D test evidence already exists; will not overwrite")
    trainer, _, _ = import_runtime_modules()
    if {"torch", "ray", "transformers", "vllm"}.intersection(sys.modules):
        raise RuntimeError("Protocol197 Gate D parent imported model/runtime modules")
    before = trainer.execution_source_hashes()
    if set(before) != set(SOURCE_PATHS):
        raise RuntimeError("Protocol197 Gate D source map is incomplete")
    command = [
        PYTHON,
        "-m",
        "unittest",
        "discover",
        "-s",
        "tests",
        "-p",
        "test_r3_protocol197*.py",
        "-v",
    ]
    compile_command = [
        PYTHON,
        "-m",
        "py_compile",
        *(str(REPO_ROOT / relative_path) for relative_path in GATE_D_COMPILE_PATHS),
    ]
    env = safe_job_environment()
    compile_result = subprocess.run(
        compile_command,
        cwd=REPO_ROOT,
        env=env,
        capture_output=True,
        text=True,
        timeout=300,
        check=False,
    )
    compile_output = compile_result.stdout + compile_result.stderr
    if compile_result.returncode != 0:
        failure_log = (
            "=== PINNED PY_COMPILE ===\n"
            + compile_output
            + f"\ncompile_return_code={compile_result.returncode}\n"
        ).encode("utf-8")
        failure_path = preserve_gate_failure_output("gate_d_compile", failure_log)
        raise RuntimeError(f"Protocol197 pinned exact-source py_compile failed; output preserved at {failure_path}")
    result = subprocess.run(
        command,
        cwd=REPO_ROOT,
        env=env,
        capture_output=True,
        text=True,
        timeout=1800,
        check=False,
    )
    suite_output = result.stdout + result.stderr
    try:
        count, skipped = parse_unittest_summary(suite_output, result.returncode)
    except RuntimeError:
        failure_path = preserve_gate_failure_output(
            "gate_d_unittest", suite_output.encode("utf-8", "replace")
        )
        raise RuntimeError(f"Protocol197 exact-source unittest failed; output preserved at {failure_path}")
    supervisor_test_command = [PYTHON, str(SUPERVISOR_PATH), "self-test"]
    supervisor_test = subprocess.run(
        supervisor_test_command,
        cwd=REPO_ROOT,
        env=env,
        capture_output=True,
        text=True,
        timeout=180,
        check=False,
    )
    supervisor_output = supervisor_test.stdout + supervisor_test.stderr
    if supervisor_test.returncode != 0:
        failure_path = preserve_gate_failure_output(
            "gate_d_supervisor", supervisor_output.encode("utf-8", "replace")
        )
        raise RuntimeError(f"Protocol197 actual tmux supervisor self-test failed; output preserved at {failure_path}")
    try:
        supervisor_record = json.loads(supervisor_test.stdout)
    except json.JSONDecodeError as exc:
        raise RuntimeError("Protocol197 tmux supervisor self-test emitted invalid JSON") from exc
    try:
        cases = validate_supervisor_selftest_result(supervisor_record)
    except RuntimeError:
        failure_path = preserve_gate_failure_output(
            "gate_d_supervisor", supervisor_output.encode("utf-8", "replace")
        )
        raise RuntimeError(f"Protocol197 actual tmux supervisor lifecycle contract failed; output preserved at {failure_path}")

    probe_output = Path("/tmp") / f"r3-p197-env-audit-{os.getpid()}-{time.time_ns()}"
    probe_command = [
        PYTHON,
        str(REPO_ROOT / SOURCE_PATHS["torchrun_environment_probe"]),
        "--repo", str(REPO_ROOT),
        "--output-root", str(probe_output),
    ]
    probe = subprocess.run(
        probe_command, cwd=REPO_ROOT, env=env, capture_output=True, text=True,
        timeout=900, check=False,
    )
    probe_output_text = probe.stdout + probe.stderr
    probe_audit_path = probe_output / "audit.json"
    if probe.returncode != 0 or probe_audit_path.is_symlink() or not probe_audit_path.is_file():
        failure_path = preserve_gate_failure_output(
            "gate_d_torchrun_environment", probe_output_text.encode("utf-8", "replace")
        )
        raise RuntimeError(f"Protocol197 real torchrun environment probe failed; output preserved at {failure_path}")
    probe_audit = read_json(probe_audit_path)
    if (
        probe_audit.get("status") != "PROTOCOL197_TORCHRUN_ENVIRONMENT_REGRESSION_PASS"
        or probe_audit.get("production_qualification") is not False
        or probe_audit.get("preserved_protocol196_sha256") is None
        or [item.get("case") for item in probe_audit.get("cases", [])] != list(GATE_D_TORCHRUN_PROBE_CASES)
        or any(item.get("rank_count") != 8 or item.get("observed") != expected for item, expected in zip(
            probe_audit.get("cases", []),
            ("REACHED_PRE_MODEL_BOUNDARY", "REACHED_PRE_MODEL_BOUNDARY", "REJECT_ENVIRONMENT_MISMATCH",
             "REJECT_ENVIRONMENT_MISMATCH", "REJECT_ENVIRONMENT_MISMATCH",
             "REJECT_ENVIRONMENT_MISMATCH"),
        ))
        or any(probe_audit.get(key) != 0 for key in (
            "model_weight_loads", "model_forwards", "generation_requests", "optimizer_updates",
            "teacher_forwards", "critic_calls", "endpoint_trajectories",
        ))
    ):
        failure_path = preserve_gate_failure_output(
            "gate_d_torchrun_environment", probe_output_text.encode("utf-8", "replace")
        )
        raise RuntimeError(f"Protocol197 real torchrun probe attestation is invalid; output preserved at {failure_path}")
    GATE_D_TORCHRUN_PROBE_ROOT.parent.mkdir(parents=True, exist_ok=True)
    shutil.copytree(probe_output, GATE_D_TORCHRUN_PROBE_ROOT)
    probe_output_hashes = {str(path.relative_to(REPO_ROOT)): sha_file(path) for path in GATE_D_TORCHRUN_PROBE_FILES}
    output = (
        "=== PINNED PY_COMPILE ===\n" + compile_output
        + "\n=== PINNED UNITTEST ===\n" + suite_output
        + "\n=== ACTUAL TMUX SUPERVISOR SELF-TEST ===\n" + supervisor_output
        + "\n=== REAL PINNED 8-RANK TORCHRUN ENVIRONMENT PROBE ===\n" + probe_output_text
    )
    after = trainer.execution_source_hashes()
    if before != after:
        raise RuntimeError("Protocol197 source bytes changed while Gate D tests were running")
    require_model_free_imports()
    head = subprocess.run(
        ["git", "rev-parse", "HEAD"], cwd=REPO_ROOT, check=True, capture_output=True, text=True
    ).stdout.strip()
    log_bytes = output.encode("utf-8")
    write_new_bytes(GATE_D_TEST_LOG, log_bytes)
    evidence = {
        "status": "R3_PROTOCOL197_GATE_D_EXACT_SOURCE_TESTS_PASS",
        "protocol": "Protocol197",
        "source_commit": head,
        "source_bindings": after,
        "source_paths": SOURCE_PATHS,
        "test_command": command,
        "compile_command": compile_command,
        "compile_return_code": compile_result.returncode,
        "compile_paths": list(GATE_D_COMPILE_PATHS),
        "runtime_identity": trainer.runtime_identity(),
        "test_count": count,
        "skipped_count": skipped,
        "passed_count": count - skipped,
        "failed_count": 0,
        "supervisor_test_command": supervisor_test_command,
        "supervisor_test_sha256": sha_bytes(supervisor_test.stdout.encode("utf-8")),
        "supervisor_test_cases": cases,
        "torchrun_probe_command": probe_command,
        "torchrun_probe_status": probe_audit.get("status"),
        "torchrun_probe_cases": [
            {"case": item["case"], "rank_count": item["rank_count"], "observed": item["observed"]}
            for item in probe_audit["cases"]
        ],
        "torchrun_probe_evidence_sha256": probe_output_hashes,
        "return_code": result.returncode,
        "test_output_path": str(GATE_D_TEST_LOG.relative_to(REPO_ROOT)),
        "test_output_sha256": sha_bytes(log_bytes),
        "model_weight_loads": 0,
        "model_forwards": 0,
        "generation_requests": 0,
        "optimizer_constructions": 0,
        "optimizer_updates": 0,
        "critic_calls": 0,
        "teacher_forwards": 0,
        "endpoint_trajectories": 0,
    }
    write_new_json(GATE_D_TEST_EVIDENCE, evidence)
    return evidence


def source_qualification_identity_fields(source_commit: str, source_branch: str) -> dict[str, str]:
    return {
        "status": "R3_PROTOCOL197_GATES_A_D_SOURCE_QUALIFICATION_PASS",
        "protocol": "Protocol197",
        "base_commit": BASE_COMMIT,
        "source_commit": source_commit,
        "source_branch": source_branch,
    }


def validate_source_qualification_identity(qualification: dict[str, Any]) -> str:
    source_commit = qualification.get("source_commit")
    source_branch = qualification.get("source_branch")
    if not isinstance(source_commit, str) or len(source_commit) != 40:
        raise RuntimeError("Protocol197 source qualification has no exact source commit")
    expected = source_qualification_identity_fields(source_commit, GITHUB_BRANCH)
    if any(qualification.get(key) != value for key, value in expected.items()):
        raise RuntimeError("Protocol197 source qualification identity mismatch")
    return source_commit


def source_qualification_input_fields(
    frozen_input_sha256: dict[str, str],
    base_endpoint_evidence_sha256: dict[str, str],
    protocol193_immutable_evidence_sha256: dict[str, str],
    prior_closed_evidence_sha256: dict[str, Any],
    runtime_identity: dict[str, Any],
) -> dict[str, Any]:
    return {
        "frozen_input_sha256": frozen_input_sha256,
        "base_endpoint_evidence_sha256": base_endpoint_evidence_sha256,
        "protocol193_immutable_evidence_sha256": protocol193_immutable_evidence_sha256,
        "prior_closed_evidence_sha256": prior_closed_evidence_sha256,
        "runtime_identity": runtime_identity,
    }


def validate_source_qualification_input_fields(
    qualification: dict[str, Any], expected_fields: dict[str, Any]
) -> None:
    if any(qualification.get(key) != value for key, value in expected_fields.items()):
        raise RuntimeError("Protocol197 source qualification no longer matches frozen inputs/runtime")


def verify_source_qualification(trainer: Any) -> dict[str, Any]:
    qualification = read_json(SOURCE_QUALIFICATION)
    observed_sources = qualification.get("execution_source_sha256")
    if not isinstance(observed_sources, dict) or set(observed_sources) != set(P197_SOURCE_PATHS):
        raise RuntimeError("Protocol197 source hash map roles differ from the frozen source inventory")
    source_commit = validate_source_qualification_identity(qualification)
    if qualification.get("source_paths") != P197_SOURCE_PATHS:
        raise RuntimeError("Protocol197 source path inventory changed after qualification")
    if qualification.get("training_config") != trainer.TRAINING_CONFIG:
        raise RuntimeError("Protocol197 training science config changed after qualification")
    expected_frozen_inputs = {
        "training_manifest_sha256": EXPECTED_TRAIN_MANIFEST,
        "training_jsonl_sha256": EXPECTED_TRAIN_JSONL,
        "model_inventory_sha256": EXPECTED_MODEL_INVENTORY,
        "model_config_sha256": "f7c4eadfbbf522470667b797a3c89be2524832d2d599797248dc304fff447c30",
        "endpoint_manifest_sha256": EXPECTED_ENDPOINT_MANIFEST,
    }
    validate_source_qualification_input_fields(
        qualification,
        source_qualification_input_fields(
            expected_frozen_inputs,
            trainer.verify_base_endpoint_evidence(),
            verify_protocol193_closed_evidence(),
            verify_preserved_prior_evidence(),
            trainer.runtime_identity(),
        ),
    )
    head = subprocess.run(
        ["git", "rev-parse", "HEAD"], cwd=REPO_ROOT, check=True, capture_output=True, text=True
    ).stdout.strip()
    ancestor = subprocess.run(
        ["git", "merge-base", "--is-ancestor", source_commit, head],
        cwd=REPO_ROOT,
        check=False,
        capture_output=True,
    )
    if ancestor.returncode != 0:
        raise RuntimeError("qualified Protocol197 source commit is not an ancestor of current checkout")
    for role, relative_path in P197_SOURCE_PATHS.items():
        result = subprocess.run(
            ["git", "show", f"{source_commit}:{relative_path}"],
            cwd=REPO_ROOT, check=False, capture_output=True,
        )
        if result.returncode != 0 or sha_bytes(result.stdout) != observed_sources.get(role):
            raise RuntimeError(f"immutable Protocol197 source blob changed or is missing: {role}")
    return qualification


def import_runtime_modules():
    additions = [str(REPO_ROOT / "scripts"), str(REPO_ROOT / "src")]
    inserted = []
    for path in additions:
        if path not in sys.path:
            sys.path.insert(0, path)
            inserted.append(path)
    try:
        trainer = importlib.import_module("r3_train_sft_protocol197")
        endpoint = importlib.import_module("r3_eval_endpoint_protocol197")
        supervisor = importlib.import_module("r3_sft_job_supervisor_protocol197")
    finally:
        for path in inserted:
            sys.path.remove(path)
    for module in (trainer, endpoint, supervisor):
        module_path = Path(module.__file__).resolve()
        if REPO_ROOT not in module_path.parents:
            raise RuntimeError(f"Protocol197 imported a module outside the qualified checkout: {module_path}")
    configure_modules(trainer, endpoint)
    return trainer, endpoint, supervisor


def configure_modules(trainer: Any, endpoint: Any) -> None:
    trainer.PROJECT_ROOT = REPO_ROOT
    trainer.RUN_DIR = RUN_ROOT
    trainer.PROTOCOL197_EXECUTION_MANIFEST = DATA_DIR / "execution_manifest_protocol197.json"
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


def protocol198_recovery_binding() -> dict[str, str]:
    """Producer-side exact recovery binding shared by seal and consumer checks."""
    return p198_recovery_binding(REPO_ROOT)


def verified_gate_e_inputs() -> tuple[dict[str, Any], dict[str, Any]]:
    validate_github_reverse_verification("gates-a-d")
    protocol198_recovery_binding()
    source_qualification = read_json(SOURCE_QUALIFICATION)
    gate_e = read_json(GATE_E_FINAL_ATTESTATION)
    rank_summary = gate_e.get("rank_summary")
    if (
        source_qualification.get("status") != "R3_PROTOCOL197_GATES_A_D_SOURCE_QUALIFICATION_PASS"
        or gate_e.get("status") != "R3_PROTOCOL197_GATE_E_LOAD_ONLY_FSDP_MEMORY_PASS"
        or gate_e.get("source_qualification_sha256") != sha_file(SOURCE_QUALIFICATION)
        or gate_e.get("ready_attestation_sha256") != sha_file(GATE_E_READY_MIRROR)
        or read_json(GATE_E_READY_MIRROR).get("status") != "R3_PROTOCOL197_GATE_E_READY_TO_LOAD"
        or gate_e.get("source_bindings") != source_qualification.get("execution_source_sha256")
        or gate_e.get("model_inventory_sha256") != EXPECTED_MODEL_INVENTORY
        or gate_e.get("model_weight_loads") != 8
        or not isinstance(rank_summary, dict)
        or rank_summary.get("rank_count") != 8
        or rank_summary.get("model_weight_loads") != 8
        or rank_summary.get("minimum_device_free_after_wrap_bytes", -1) < GATE_E_MIN_FREE_BYTES
        or any(gate_e.get(name) != 0 for name in (
            "model_forwards", "generation_requests", "optimizer_constructions",
            "optimizer_updates", "critic_calls", "teacher_forwards", "endpoint_trajectories",
        ))
        or gate_e.get("training_run_root_absent") is not True
        or gate_e.get("endpoint_run_root_absent") is not True
        or gate_e.get("protocol197_training_authorization_absent") is not True
        or gate_e.get("protocol197_execution_binding_absent") is not True
        or gate_e.get("optimizer_updates") != 0
        or gate_e.get("generation_requests") != 0
        or gate_e.get("model_forwards") != 0
        or gate_e.get("endpoint_trajectories") != 0
        or GATE_E_FINAL_ATTESTATION != GATE_E_GITHUB_EVIDENCE
    ):
        raise RuntimeError("Protocol197 Gate E is not fully validated and GitHub reverse-verified")
    return source_qualification, gate_e


def verify_protocol198_source_qualification(trainer: Any) -> dict[str, Any]:
    qualification = read_json(P198_SOURCE_QUALIFICATION)
    source_map = trainer.protocol198_source_hashes()
    source_paths = trainer.protocol198_source_paths()
    if (
        qualification.get("status") != "R3_PROTOCOL198_SOURCE_QUALIFICATION_PASS"
        or qualification.get("protocol") != "Protocol198"
        or qualification.get("source_paths") != source_paths
        or qualification.get("execution_source_sha256") != source_map
        or qualification.get("training_config") != trainer.TRAINING_CONFIG
        or qualification.get("frozen_input_sha256") != {
            "training_manifest_sha256": EXPECTED_TRAIN_MANIFEST,
            "training_jsonl_sha256": EXPECTED_TRAIN_JSONL,
            "model_inventory_sha256": EXPECTED_MODEL_INVENTORY,
            "model_config_sha256": "f7c4eadfbbf522470667b797a3c89be2524832d2d599797248dc304fff447c30",
            "endpoint_manifest_sha256": EXPECTED_ENDPOINT_MANIFEST,
        }
        or qualification.get("runtime_identity") != trainer.runtime_identity()
        or qualification.get("original_p197_source_qualification_sha256") != P197_SOURCE_QUALIFICATION_SHA256
        or qualification.get("original_gate_e_final_attestation_sha256") != P197_GATE_E_FINAL_SHA256
    ):
        raise RuntimeError("Protocol198 source qualification differs from frozen inputs/runtime/source bytes")
    source_commit = qualification.get("source_commit")
    if not isinstance(source_commit, str) or len(source_commit) != 40:
        raise RuntimeError("Protocol198 source qualification lacks an exact source commit")
    head = subprocess.run(["git", "rev-parse", "HEAD"], cwd=REPO_ROOT, capture_output=True, text=True, check=True).stdout.strip()
    verify_git_ancestor(source_commit, head)
    verify_source_commit_files(source_commit, source_map, source_paths)
    protocol198_recovery_binding()
    return qualification


def protocol198_training_dispatch_spec(
    authorization_sha256: str,
    execution_binding_sha256: str,
) -> dict[str, Any]:
    """Single command/env/path constructor used by Gate D and real dispatch."""
    job_id = JOB_TRAIN
    claim_path = STATUS_ROOT / f"{job_id}.claim.json"
    result_path = STATUS_ROOT / f"{job_id}.dispatch.json"
    log_path = STATUS_ROOT / f"{job_id}.stdout_stderr.log"
    submission_path = STATUS_ROOT / f"{job_id}.tmux_submission_attempted.json"
    environment = safe_job_environment()
    environment.update({
        "R3_PROTOCOL197_STAGE": "training",
        "R3_PROTOCOL197_JOB_ID": job_id,
        "R3_PROTOCOL197_CLAIM_PATH": str(claim_path),
        "R3_PROTOCOL197_AUTHORIZATION_SHA256": authorization_sha256,
        "R3_PROTOCOL197_EXECUTION_BINDING_SHA256": execution_binding_sha256,
    })
    return {
        "stage": "training",
        "job_id": job_id,
        "session_name": "r3_sft_protocol197_training_seed17",
        "argv": [
            PYTHON, "-m", "torch.distributed.run", "--standalone", "--nnodes=1",
            "--nproc_per_node=8", "--max_restarts=0", str(Path(__file__).resolve()), "training-child",
        ],
        "cwd": str(REPO_ROOT),
        "environment": environment,
        "claim_path": claim_path,
        "result_path": result_path,
        "log_path": log_path,
        "submission_path": submission_path,
        "supervisor_path": SUPERVISOR_PATH,
    }


def protocol198_dispatch_spec_evidence(spec: dict[str, Any]) -> dict[str, Any]:
    """Serialize the shared production/Gate-D spec without lossy normalization."""
    return {
        "stage": spec["stage"],
        "job_id": spec["job_id"],
        "session_name": spec["session_name"],
        "argv": spec["argv"],
        "cwd": spec["cwd"],
        "claim_path": str(spec["claim_path"]),
        "result_path": str(spec["result_path"]),
        "log_path": str(spec["log_path"]),
        "submission_path": str(spec["submission_path"]),
        "supervisor_path": str(spec["supervisor_path"]),
        "environment": spec["environment"],
    }


def protocol198_require_gate_d_dispatch_spec_match(
    recorded: dict[str, Any], observed: dict[str, Any]
) -> None:
    """Require the live dispatch spec to match Gate D except the two auth digests."""
    if not isinstance(recorded, dict) or set(recorded) != set(observed):
        raise RuntimeError("Protocol198 dispatch specification fields differ from Gate D")
    old_environment = recorded.get("environment")
    new_environment = observed.get("environment")
    if not isinstance(old_environment, dict) or not isinstance(new_environment, dict):
        raise RuntimeError("Protocol198 Gate D dispatch environment is malformed")
    normalized_environment = dict(new_environment)
    normalized_environment["R3_PROTOCOL197_AUTHORIZATION_SHA256"] = "AUTHORIZATION_SHA256_PENDING"
    normalized_environment["R3_PROTOCOL197_EXECUTION_BINDING_SHA256"] = "EXECUTION_BINDING_SHA256_PENDING"
    if (
        {key: value for key, value in recorded.items() if key != "environment"}
        != {key: value for key, value in observed.items() if key != "environment"}
        or old_environment != normalized_environment
    ):
        raise RuntimeError("Protocol198 live dispatch command/environment differs from Gate D except exact auth hashes")


def protocol198_attested_source_bindings(trainer: Any) -> dict[str, str]:
    """Return the complete P198 source map used by qualification and Gate D."""
    bindings = trainer.protocol198_source_hashes()
    paths = trainer.protocol198_source_paths()
    if not isinstance(bindings, dict) or set(bindings) != set(paths):
        raise RuntimeError("Protocol198 source attestation requires the complete role/path inventory")
    return dict(bindings)


def protocol198_require_source_bindings_match(observed: Any, trainer: Any) -> None:
    expected = protocol198_attested_source_bindings(trainer)
    if not isinstance(observed, dict) or observed != expected:
        raise RuntimeError("Protocol198 Gate D source bindings differ from the complete qualified P198 source map")


def protocol198_require_source_qualification_bindings(qualification: Any, trainer: Any) -> None:
    expected = protocol198_attested_source_bindings(trainer)
    if not isinstance(qualification, dict) or qualification.get("execution_source_sha256") != expected:
        raise RuntimeError("Protocol198 source qualification differs from the complete qualified P198 source map")


def protocol198_pre_model_helper(trainer: Any, *, phase: str) -> dict[str, Any]:
    """Read-only preparation shared by Gate D, authorization, preflight and dispatch."""
    if phase not in {"gate-d", "seal", "training-preflight", "dispatch"}:
        raise ValueError(f"unknown Protocol198 pre-model phase: {phase}")
    require_model_free_imports()
    if phase in {"gate-d", "seal"}:
        require_absent(
            AUTHORIZATION, EXECUTION_BINDING, DATA_EXECUTION_BINDING,
            P198_TRAINING_AUTHORIZATION, P198_TRAINING_AUTH_BINDING,
            P198_AUTH_SEAL_ATTESTATION, P198_TRAINING_AUTH_REVERSE_VERIFICATION,
        )
    else:
        if AUTHORIZATION.is_symlink() or not AUTHORIZATION.is_file():
            raise RuntimeError("Protocol198 pre-model helper requires the exact machine authorization")
        if EXECUTION_BINDING.is_symlink() or not EXECUTION_BINDING.is_file():
            raise RuntimeError("Protocol198 pre-model helper requires the exact execution binding")
    require_absent(RUN_ROOT, ENDPOINT_ROOT)
    if STATUS_ROOT.is_symlink() or not STATUS_ROOT.is_dir():
        raise RuntimeError("Protocol198 pre-model helper requires the existing safe status root")
    spec = protocol198_training_dispatch_spec(
        sha_file(AUTHORIZATION) if AUTHORIZATION.is_file() else "AUTHORIZATION_SHA256_PENDING",
        sha_file(EXECUTION_BINDING) if EXECUTION_BINDING.is_file() else "EXECUTION_BINDING_SHA256_PENDING",
    )
    require_absent(
        spec["claim_path"], spec["result_path"], spec["log_path"],
        spec["submission_path"], STATUS_ROOT / f"{JOB_TRAIN}.claim_attestation.json",
        STATUS_ROOT / f"{JOB_ENDPOINT}.claim.json",
        STATUS_ROOT / f"{JOB_ENDPOINT}.dispatch.json",
        STATUS_ROOT / f"{JOB_ENDPOINT}.stdout_stderr.log",
        STATUS_ROOT / f"{JOB_ENDPOINT}.tmux_submission_attempted.json",
        STATUS_ROOT / f"{JOB_ENDPOINT}.claim_attestation.json",
    )
    preflight_path = STATUS_ROOT / "protocol197_training_preflight_attestation.json"
    trainer_preflight_path = STATUS_ROOT / "training_preflight.json"
    launch_audit_path = STATUS_ROOT / "protocol197_training_launch_audit.json"
    if phase == "dispatch":
        for path, label in (
            (preflight_path, "Protocol198 training preflight attestation"),
            (trainer_preflight_path, "Protocol198 trainer preflight"),
            (launch_audit_path, "Protocol198 immediate launch audit"),
        ):
            if path.is_symlink() or not path.is_file():
                raise RuntimeError(f"{label} must be a regular non-symlink file: {path}")
        preflight_record = read_json(preflight_path)
        launch_record = read_json(launch_audit_path)
        if (
            preflight_record.get("status") != "R3_PROTOCOL197_MODEL_FREE_TRAINING_PREFLIGHT_PASS"
            or preflight_record.get("protocol197_authorization_sha256") != sha_file(AUTHORIZATION)
            or preflight_record.get("protocol197_execution_binding_sha256") != sha_file(EXECUTION_BINDING)
            or any(preflight_record.get(key) != 0 for key in (
                "model_loads", "model_forwards", "generation_requests", "optimizer_updates",
                "critic_calls", "teacher_forwards", "endpoint_trajectories",
            ))
            or launch_record.get("status") != "R3_PROTOCOL197_TRAINING_LAUNCH_AUDIT_PASS"
            or launch_record.get("protocol197_authorization_sha256") != sha_file(AUTHORIZATION)
            or launch_record.get("protocol197_execution_binding_sha256") != sha_file(EXECUTION_BINDING)
            or any(launch_record.get(key) != 0 for key in (
                "model_loads", "model_forwards", "generation_requests", "optimizer_updates",
                "critic_calls", "teacher_forwards", "endpoint_trajectories",
            ))
        ):
            raise RuntimeError("Protocol198 dispatch did not receive exact model-free preflight/launch evidence")
    else:
        require_absent(trainer_preflight_path, preflight_path, launch_audit_path)
    if phase == "gate-d":
        require_absent(P198_GATE_D_PREFLIGHT, P198_GATE_D_PREFLIGHT_LOG)
    for parent in (STATUS_ROOT, P198_EVIDENCE_ROOT):
        if parent.is_symlink() or not parent.is_dir() or not os.access(parent, os.W_OK | os.X_OK):
            raise RuntimeError(f"Protocol198 pre-model output parent is unsafe/not writable: {parent}")
    trainer_modules = import_runtime_modules()
    imported_trainer, endpoint, supervisor = trainer_modules
    if imported_trainer is not trainer:
        raise RuntimeError("Protocol198 pre-model helper received a noncanonical trainer module")
    require_model_free_imports()
    source_qualification = verify_protocol198_source_qualification(trainer)
    gate_d = None if phase == "gate-d" else verify_protocol198_gate_d_preflight(trainer)
    p197_source_qualification, gate_e = verified_gate_e_inputs()
    prior = verify_preserved_prior_evidence()
    protocol193 = verify_protocol193_closed_evidence()
    base = trainer.verify_base_endpoint_evidence()
    model_files = verify_model_inventory_on_disk(trainer)
    manifest_path = DATA_DIR / "training_manifest.json"
    jsonl_path = DATA_DIR / "selected19_sft.jsonl"
    endpoint_manifest = REPO_ROOT / "docs/evidence/r3_text_reconstructed_20261002/manifests/paired_n20_endpoint_manifest.json"
    input_hashes = {
        "training_manifest_sha256": sha_file(manifest_path),
        "training_jsonl_sha256": sha_file(jsonl_path),
        "model_inventory_sha256": sha_file(trainer.MODEL_INVENTORY),
        "model_config_sha256": sha_file(trainer.MODEL_DIR / "config.json"),
        "endpoint_manifest_sha256": sha_file(endpoint_manifest),
    }
    expected_inputs = {
        "training_manifest_sha256": EXPECTED_TRAIN_MANIFEST,
        "training_jsonl_sha256": EXPECTED_TRAIN_JSONL,
        "model_inventory_sha256": EXPECTED_MODEL_INVENTORY,
        "model_config_sha256": "f7c4eadfbbf522470667b797a3c89be2524832d2d599797248dc304fff447c30",
        "endpoint_manifest_sha256": EXPECTED_ENDPOINT_MANIFEST,
    }
    if input_hashes != expected_inputs or trainer.TRAINING_CONFIG != source_qualification.get("training_config"):
        raise RuntimeError("Protocol198 pre-model helper detected frozen science/runtime input drift")
    fresh_host = trainer.live_host_audit()
    require_expected_host_audit(fresh_host)
    tmux_version = subprocess.run(["tmux", "-V"], capture_output=True, text=True, timeout=10, check=False)
    if tmux_version.returncode != 0 or supervisor.session_exists(spec["session_name"]):
        raise RuntimeError("Protocol198 pre-model transport gate failed or exact training session already exists")
    import_origins = {
        name: str(Path(module.__file__).resolve())
        for name, module in (("trainer", trainer), ("endpoint", endpoint), ("supervisor", supervisor))
    }
    for path in import_origins.values():
        if REPO_ROOT not in Path(path).parents:
            raise RuntimeError(f"Protocol198 pre-model import escaped the verified repository: {path}")
    record = {
        "protocol": "Protocol198",
        "phase": phase,
        "host": fresh_host.get("host"),
        "pre_model_helper_source_sha256": sha_file(REPO_ROOT / "scripts/r3_protocol197_executor.py"),
        "p198_source_qualification_sha256": sha_file(P198_SOURCE_QUALIFICATION),
        "gate_d_preflight_sha256": sha_file(P198_GATE_D_PREFLIGHT) if gate_d else None,
        "p197_source_qualification_sha256": sha_file(SOURCE_QUALIFICATION),
        "gate_e_final_attestation_sha256": sha_file(GATE_E_FINAL_ATTESTATION),
        "gate_e_closeout_reverse_sha256": sha_file(P198_CLOSEOUT_REVERSE_VERIFICATION),
        "training_manifest_sha256": input_hashes["training_manifest_sha256"],
        "training_jsonl_sha256": input_hashes["training_jsonl_sha256"],
        "model_inventory_sha256": input_hashes["model_inventory_sha256"],
        "model_config_sha256": input_hashes["model_config_sha256"],
        "endpoint_manifest_sha256": input_hashes["endpoint_manifest_sha256"],
        "model_inventory_file_count": len(model_files),
        "runtime_identity": trainer.runtime_identity(),
        "source_bindings": protocol198_attested_source_bindings(trainer),
        "import_origins": import_origins,
        "argv": spec["argv"],
        "cwd": spec["cwd"],
        "environment": spec["environment"],
        "dispatch_spec": protocol198_dispatch_spec_evidence(spec),
        "environment_sha256": canonical_sha(spec["environment"]),
        "authorization_sha256": spec["environment"]["R3_PROTOCOL197_AUTHORIZATION_SHA256"],
        "execution_binding_sha256": spec["environment"]["R3_PROTOCOL197_EXECUTION_BINDING_SHA256"],
        "stdout_stderr_log_path": str(spec["log_path"]),
        "stdout_stderr_log_parent_exists_writable": True,
        "claim_path_absent": True,
        "dispatch_result_path_absent": True,
        "submission_marker_absent": True,
        "training_run_root_absent": True,
        "endpoint_run_root_absent": True,
        "p197_gate_e_retry": False,
        "training_authorization_present": AUTHORIZATION.is_file(),
        "p197_execution_binding_present": EXECUTION_BINDING.is_file(),
        "p197_source_qualification": p197_source_qualification["status"],
        "gate_e_status": gate_e["status"],
        "preserved_prior_evidence_sha256": prior,
        "protocol193_immutable_evidence_sha256": protocol193,
        "base_endpoint_evidence_sha256": base,
        "fresh_host_audit": fresh_host,
        "tmux_version": tmux_version.stdout.strip(),
        "exact_training_session_absent": True,
        "claim_created": False,
        "run_root_created": False,
        "launch_suppressed": True,
        "gate_d_preflight_record": gate_d,
        **ZERO_ACTIVITY,
    }
    if gate_d is not None:
        protocol198_require_gate_d_dispatch_spec_match(gate_d.get("dispatch_spec"), record["dispatch_spec"])
    require_zero_activity(record)
    return record


def verify_protocol198_gate_d_preflight(trainer: Any) -> dict[str, Any]:
    if P198_GATE_D_PREFLIGHT.is_symlink() or not P198_GATE_D_PREFLIGHT.is_file():
        raise RuntimeError("Protocol198 Gate D live pre-model preflight is missing or unsafe")
    if P198_GATE_D_PREFLIGHT_LOG.is_symlink() or not P198_GATE_D_PREFLIGHT_LOG.is_file():
        raise RuntimeError("Protocol198 Gate D preflight log is missing or unsafe")
    record = read_json(P198_GATE_D_PREFLIGHT)
    if (
        record.get("status") != "R3_PROTOCOL198_GATE_D_LIVE_PREMODEL_PREFLIGHT_PASS"
        or record.get("protocol") != "Protocol198"
        or record.get("phase") != "gate-d"
        or record.get("pre_model_helper_source_sha256") != sha_file(REPO_ROOT / "scripts/r3_protocol197_executor.py")
        or record.get("p198_source_qualification_sha256") != sha_file(P198_SOURCE_QUALIFICATION)
        or record.get("preflight_log_sha256") != sha_file(P198_GATE_D_PREFLIGHT_LOG)
        or record.get("claim_created") is not False
        or record.get("run_root_created") is not False
        or record.get("launch_suppressed") is not True
    ):
        raise RuntimeError("Protocol198 Gate D attestation no longer matches the exact qualified pre-model helper")
    protocol198_require_source_bindings_match(record.get("source_bindings"), trainer)
    require_zero_activity(record)
    logged_record = dict(record)
    logged_record.pop("preflight_log_sha256", None)
    expected_log = (json.dumps(logged_record, sort_keys=True, indent=2, ensure_ascii=False) + "\n").encode("utf-8")
    if P198_GATE_D_PREFLIGHT_LOG.read_bytes() != expected_log:
        raise RuntimeError("Protocol198 Gate D log does not preserve the exact preflight record")
    return record


def protocol198_gate_d_preflight() -> dict[str, Any]:
    require_model_free_imports()
    record = protocol198_pre_model_helper(import_runtime_modules()[0], phase="gate-d")
    record["status"] = "R3_PROTOCOL198_GATE_D_LIVE_PREMODEL_PREFLIGHT_PASS"
    record["protocol"] = "Protocol198"
    raw = (json.dumps(record, sort_keys=True, indent=2, ensure_ascii=False) + "\n").encode("utf-8")
    write_new_bytes(P198_GATE_D_PREFLIGHT_LOG, raw)
    record["preflight_log_sha256"] = sha_bytes(raw)
    write_new_json(P198_GATE_D_PREFLIGHT, record)
    return record


def expected_training_authorization_payload(
    trainer: Any,
    source_qualification: dict[str, Any],
    gate_e: dict[str, Any],
) -> dict[str, Any]:
    return {
        "status": "R3_PROTOCOL197_MODEL_CALL_AUTHORIZED",
        "protocol": "Protocol197",
        "scope": "one_fresh_selected19_sft_and_one_frozen_40_key_endpoint",
        "base_commit": BASE_COMMIT,
        "source_qualification_sha256": sha_file(SOURCE_QUALIFICATION),
        "gate_e_attestation_sha256": sha_file(GATE_E_FINAL_ATTESTATION),
        "gate_e_github_reverse_verification_sha256": sha_file(P198_CLOSEOUT_REVERSE_VERIFICATION),
        "training_config": trainer.TRAINING_CONFIG,
        "training_manifest_sha256": EXPECTED_TRAIN_MANIFEST,
        "training_jsonl_sha256": EXPECTED_TRAIN_JSONL,
        "model_inventory_sha256": EXPECTED_MODEL_INVENTORY,
        "model_config_sha256": "f7c4eadfbbf522470667b797a3c89be2524832d2d599797248dc304fff447c30",
        "endpoint_manifest_sha256": EXPECTED_ENDPOINT_MANIFEST,
        "legacy_protocol187_execution_manifest_sha256": EXPECTED_PROTOCOL187_BINDING,
        "base_endpoint_evidence_sha256": trainer.EXPECTED_BASE_ENDPOINT_EVIDENCE_SHA256,
        "runtime_identity": trainer.runtime_identity(),
        "source_bindings": trainer.execution_source_hashes(),
        "training_run_root": str(RUN_ROOT),
        "endpoint_run_root": str(ENDPOINT_ROOT),
        "status_root": str(STATUS_ROOT),
        "one_shot": {"training_dispatches": 1, "endpoint_dispatches": 1, "resume": False, "retry": False},
        "forbidden": ["TASK04", "R4", "extra_seed", "blind", "Terminal-Bench", "credit_experiments", "cleanup"],
        "gate_e_rank_summary": gate_e.get("rank_summary"),
        "gate_d_preflight_sha256": sha_file(P198_GATE_D_PREFLIGHT),
        "recovery198": protocol198_recovery_binding(),
    }


def expected_execution_binding_payload(
    trainer: Any,
    authorization_sha256: str,
    source_qualification: dict[str, Any],
    gate_e: dict[str, Any],
) -> dict[str, Any]:
    return {
        "status": "R3_PROTOCOL197_EXECUTION_BINDING_FROZEN",
        "protocol": "Protocol197",
        "base_commit": BASE_COMMIT,
        "r3_execution_commit": BASE_COMMIT,
        "legacy_protocol187_execution_manifest_sha256": EXPECTED_PROTOCOL187_BINDING,
        "original_training_manifest_sha256": EXPECTED_TRAIN_MANIFEST,
        "training_jsonl_sha256": EXPECTED_TRAIN_JSONL,
        "model_inventory_sha256": EXPECTED_MODEL_INVENTORY,
        "model_config_sha256": "f7c4eadfbbf522470667b797a3c89be2524832d2d599797248dc304fff447c30",
        "endpoint_manifest_sha256": EXPECTED_ENDPOINT_MANIFEST,
        "base_endpoint_evidence_sha256": trainer.EXPECTED_BASE_ENDPOINT_EVIDENCE_SHA256,
        "source_qualification_sha256": sha_file(SOURCE_QUALIFICATION),
        "gate_e_attestation_sha256": sha_file(GATE_E_FINAL_ATTESTATION),
        "gate_e_github_reverse_verification_sha256": sha_file(P198_CLOSEOUT_REVERSE_VERIFICATION),
        "runtime_identity": trainer.runtime_identity(),
        "training_run_root": str(RUN_ROOT),
        "endpoint_run_root": str(ENDPOINT_ROOT),
        "status_root": str(STATUS_ROOT),
        "model_path": str(trainer.MODEL_DIR),
        "training_config": trainer.TRAINING_CONFIG,
        "execution_source_sha256": trainer.execution_source_hashes(),
        "authorization_sha256": authorization_sha256,
        "gate_e_rank_summary": gate_e.get("rank_summary"),
        "source_commit": read_json(SOURCE_QUALIFICATION).get("source_commit"),
        "gate_d_preflight_sha256": sha_file(P198_GATE_D_PREFLIGHT),
        "recovery198": protocol198_recovery_binding(),
    }


def seal_training_authorization() -> dict[str, Any]:
    """Seal the single fresh training+endpoint authorization after GitHub-verified Gate E."""

    require_model_free_imports()
    data_binding_copy = DATA_EXECUTION_BINDING
    require_absent(RUN_ROOT, ENDPOINT_ROOT)
    trainer, _, _ = import_runtime_modules()
    if {"torch", "ray", "transformers", "vllm"}.intersection(sys.modules):
        raise RuntimeError("Protocol197 authorization sealer imported a model/runtime module")
    pre_model = protocol198_pre_model_helper(trainer, phase="seal")
    source_qualification = verify_protocol198_source_qualification(trainer)
    protocol198_require_source_qualification_bindings(source_qualification, trainer)
    _, gate_e = verified_gate_e_inputs()
    verify_preserved_prior_evidence()
    verify_protocol193_closed_evidence()
    verify_model_inventory_on_disk(trainer)
    manifest_path = DATA_DIR / "training_manifest.json"
    jsonl_path = DATA_DIR / "selected19_sft.jsonl"
    if (
        sha_file(manifest_path) != EXPECTED_TRAIN_MANIFEST
        or sha_file(jsonl_path) != EXPECTED_TRAIN_JSONL
        or sha_file(trainer.MODEL_INVENTORY) != EXPECTED_MODEL_INVENTORY
        or sha_file(trainer.MODEL_DIR / "config.json") != "f7c4eadfbbf522470667b797a3c89be2524832d2d599797248dc304fff447c30"
        or trainer.TRAINING_CONFIG.get("seed") != 17
    ):
        raise RuntimeError("Protocol197 authorization sealer detected frozen input/source/config drift")
    fresh_host = pre_model["fresh_host_audit"]
    if fresh_host.get("disk_projected_free_bytes", -1) < DISK_GUARD:
        raise RuntimeError("Protocol197 fresh pre-authorization disk projection is below the frozen guard")
    auth = expected_training_authorization_payload(trainer, source_qualification, gate_e)
    binding = expected_execution_binding_payload(trainer, "", source_qualification, gate_e)
    auth_bytes = (json.dumps(auth, sort_keys=True, indent=2, ensure_ascii=False) + "\n").encode()
    auth_sha = sha_bytes(auth_bytes)
    binding = expected_execution_binding_payload(trainer, auth_sha, source_qualification, gate_e)
    binding_bytes = (json.dumps(binding, sort_keys=True, indent=2, ensure_ascii=False) + "\n").encode()
    # Validate every target and parent before writing any authorized bytes.
    for path, expected_bytes in (
        (AUTHORIZATION, auth_bytes),
        (EXECUTION_BINDING, binding_bytes),
        (data_binding_copy, binding_bytes),
        (P198_TRAINING_AUTHORIZATION, auth_bytes),
        (P198_TRAINING_AUTH_BINDING, binding_bytes),
    ):
        if path.is_symlink() or path.parent.is_symlink() or not path.parent.is_dir():
            raise RuntimeError(f"Protocol197 authorization target/parent is not clean and ready: {path}")
        if path.exists() and (not path.is_file() or path.read_bytes() != expected_bytes):
            raise RuntimeError(f"Protocol197 existing authorization artifact conflicts with expected bytes: {path}")
        if not os.access(path.parent, os.W_OK | os.X_OK):
            raise RuntimeError(f"Protocol197 authorization parent is not writable: {path.parent}")
    if {"torch", "ray", "transformers", "vllm"}.intersection(sys.modules):
        raise RuntimeError("Protocol197 authorization sealer imported model/runtime modules before durable write")
    materialize_exact_bytes(AUTHORIZATION, auth_bytes, mode=0o600)
    materialize_exact_bytes(EXECUTION_BINDING, binding_bytes)
    materialize_exact_bytes(data_binding_copy, binding_bytes)
    materialize_exact_bytes(P198_TRAINING_AUTHORIZATION, auth_bytes)
    materialize_exact_bytes(P198_TRAINING_AUTH_BINDING, binding_bytes)
    seal_attestation = {
        "status": "R3_PROTOCOL197_TRAINING_AUTHORIZATION_SEALED_PENDING_GITHUB_REVERSE_VERIFICATION",
        "protocol": "Protocol197",
        "authorization_sha256": sha_file(AUTHORIZATION),
        "execution_binding_sha256": sha_file(EXECUTION_BINDING),
        "data_binding_sha256": sha_file(data_binding_copy),
        "protocol198_authorization_sha256": sha_file(P198_TRAINING_AUTHORIZATION),
        "protocol198_execution_binding_sha256": sha_file(P198_TRAINING_AUTH_BINDING),
        "source_qualification_sha256": sha_file(SOURCE_QUALIFICATION),
        "gate_d_preflight_sha256": sha_file(P198_GATE_D_PREFLIGHT),
        "gate_e_attestation_sha256": sha_file(GATE_E_FINAL_ATTESTATION),
        "gate_e_reverse_verification_sha256": sha_file(GATE_E_REVERSE_VERIFICATION),
        "gates_a_d_reverse_verification_sha256": sha_file(GATE_AD_REVERSE_VERIFICATION),
        "fresh_host_audit": fresh_host,
        "model_weight_loads": 0,
        "model_forwards": 0,
        "generation_requests": 0,
        "optimizer_constructions": 0,
        "optimizer_updates": 0,
        "critic_calls": 0,
        "teacher_forwards": 0,
        "endpoint_trajectories": 0,
    }
    if TRAINING_AUTH_SEAL_ATTESTATION.exists() or TRAINING_AUTH_SEAL_ATTESTATION.is_symlink():
        existing = read_json(TRAINING_AUTH_SEAL_ATTESTATION)
        for key, value in seal_attestation.items():
            if key == "fresh_host_audit":
                continue
            if existing.get(key) != value:
                raise RuntimeError("Protocol197 existing authorization seal attestation differs from exact inputs")
        require_expected_host_audit(existing.get("fresh_host_audit", {}))
        seal_attestation = existing
    else:
        write_new_json(TRAINING_AUTH_SEAL_ATTESTATION, seal_attestation)
    return seal_attestation


def validate_binding_and_authorization(trainer: Any) -> tuple[dict[str, Any], dict[str, Any]]:
    source_qualification, gate_e = verified_gate_e_inputs()
    verify_protocol198_source_qualification(trainer)
    validate_github_reverse_verification("protocol198-training-authorization")
    gate_e_digest = sha_file(GATE_E_FINAL_ATTESTATION)
    if gate_e.get("status") != "R3_PROTOCOL197_GATE_E_LOAD_ONLY_FSDP_MEMORY_PASS":
        raise RuntimeError("Protocol197 authorization cannot be used without a passed Gate E attestation")
    binding = read_json(EXECUTION_BINDING)
    authorization = read_json(AUTHORIZATION)
    manifest = json.loads((DATA_DIR / "training_manifest.json").read_text(encoding="utf-8"))
    observed_sources = source_bindings(trainer)
    expected_binding = expected_execution_binding_payload(
        trainer, sha_file(AUTHORIZATION), source_qualification, gate_e
    )
    require_exact_recovery_binding(expected_binding["recovery198"], binding.get("recovery198"))
    if set(binding) != set(expected_binding) or any(
        binding.get(key) != value for key, value in expected_binding.items()
    ):
        raise RuntimeError("Protocol197 execution binding differs from committed frozen inputs/source/roots")
    trainer_binding_path = DATA_EXECUTION_BINDING
    trainer_binding = read_json(trainer_binding_path)
    if trainer_binding != binding or sha_file(trainer_binding_path) != sha_file(EXECUTION_BINDING):
        raise RuntimeError("server training-data binding is not byte-identical to the committed Protocol197 binding")
    expected_auth = expected_training_authorization_payload(trainer, source_qualification, gate_e)
    expected_auth["gate_e_attestation_sha256"] = gate_e_digest
    require_exact_recovery_binding(expected_auth["recovery198"], authorization.get("recovery198"))
    if set(authorization) != set(expected_auth) or any(
        authorization.get(key) != value for key, value in expected_auth.items()
    ):
        raise RuntimeError("Protocol197 authorization does not exactly match the one-run scope")
    for canonical, legacy in (
        (P198_TRAINING_AUTHORIZATION, AUTHORIZATION),
        (P198_TRAINING_AUTH_BINDING, EXECUTION_BINDING),
    ):
        if canonical.is_symlink() or not canonical.is_file() or canonical.read_bytes() != legacy.read_bytes():
            raise RuntimeError(f"Protocol198 canonical artifact differs from its trainer consumer copy: {canonical}")
    seal = read_json(P198_AUTH_SEAL_ATTESTATION)
    if (
        seal.get("status") != "R3_PROTOCOL197_TRAINING_AUTHORIZATION_SEALED_PENDING_GITHUB_REVERSE_VERIFICATION"
        or seal.get("authorization_sha256") != sha_file(AUTHORIZATION)
        or seal.get("execution_binding_sha256") != sha_file(EXECUTION_BINDING)
        or seal.get("protocol198_authorization_sha256") != sha_file(P198_TRAINING_AUTHORIZATION)
        or seal.get("protocol198_execution_binding_sha256") != sha_file(P198_TRAINING_AUTH_BINDING)
        or seal.get("gate_d_preflight_sha256") != sha_file(P198_GATE_D_PREFLIGHT)
        or any(seal.get(key) != 0 for key in (
            "model_weight_loads", "model_forwards", "generation_requests",
            "optimizer_constructions", "optimizer_updates", "critic_calls",
            "teacher_forwards", "endpoint_trajectories",
        ))
    ):
        raise RuntimeError("Protocol198 training authorization seal attestation is missing or mismatched")
    if manifest.get("r3_execution_commit") != BASE_COMMIT:
        raise RuntimeError("frozen R3 training manifest base execution commit mismatch")
    return binding, authorization


def verify_preserved_prior_evidence() -> dict[str, Any]:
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
    p196_gate_e = R3_ROOT / "status_protocol196_20261007/gate_e_model_load_only"
    if p196_gate_e.is_symlink() or not p196_gate_e.is_dir():
        raise RuntimeError("retired Protocol196 Gate E evidence directory is missing or unsafe")
    p196_entries = list(p196_gate_e.iterdir())
    if {path.name for path in p196_entries} != set(PROTOCOL196_GATE_E_IMMUTABLE_SHA256):
        raise RuntimeError("retired Protocol196 Gate E evidence inventory changed")
    p196_observed = {}
    for name, digest in PROTOCOL196_GATE_E_IMMUTABLE_SHA256.items():
        path = p196_gate_e / name
        if path.is_symlink() or not path.is_file() or sha_file(path) != digest:
            raise RuntimeError(f"retired Protocol196 Gate E evidence changed: {name}")
        p196_observed[name] = digest
    return {
        "protocol187_attempt05_run_started_sha256": sha_file(attempt05),
        "protocol189_attestation_sha256": sha_file(p189),
        "protocol193_immutable_evidence_sha256": verify_protocol193_closed_evidence(),
        "protocol194_immutable_evidence_sha256": verify_protocol194_closed_evidence(),
        "protocol196_gate_e_immutable_sha256": p196_observed,
    }


def require_model_free_imports() -> None:
    blocked = {"torch", "ray", "transformers", "vllm"}.intersection(sys.modules)
    if blocked:
        raise RuntimeError(f"model/runtime imports occurred before the Protocol197 dispatch boundary: {sorted(blocked)}")


def training_preflight() -> dict[str, Any]:
    require_model_free_imports()
    require_absent(
        RUN_ROOT,
        ENDPOINT_ROOT,
        STATUS_ROOT / "training_preflight.json",
        STATUS_ROOT / "protocol197_training_preflight_attestation.json",
        STATUS_ROOT / "protocol197_training_launch_audit.json",
        STATUS_ROOT / f"{JOB_TRAIN}.claim.json",
    )
    if STATUS_ROOT.is_symlink() or not STATUS_ROOT.is_dir():
        raise RuntimeError("Protocol197 status root must exist as a regular directory after Gate E")
    prior = verify_preserved_prior_evidence()
    trainer, _, _ = import_runtime_modules()
    binding, authorization = validate_binding_and_authorization(trainer)
    pre_model = protocol198_pre_model_helper(trainer, phase="training-preflight")
    authorization_seal = read_json(TRAINING_AUTH_SEAL_ATTESTATION)
    source_qualification = read_json(SOURCE_QUALIFICATION)
    verify_protocol198_source_qualification(trainer)
    gate_e = read_json(GATE_E_FINAL_ATTESTATION)
    if (
        authorization_seal.get("status") != "R3_PROTOCOL197_TRAINING_AUTHORIZATION_SEALED_PENDING_GITHUB_REVERSE_VERIFICATION"
        or authorization_seal.get("authorization_sha256") != sha_file(AUTHORIZATION)
        or authorization_seal.get("execution_binding_sha256") != sha_file(EXECUTION_BINDING)
        or authorization_seal.get("data_binding_sha256") != sha_file(DATA_EXECUTION_BINDING)
        or authorization_seal.get("source_qualification_sha256") != sha_file(SOURCE_QUALIFICATION)
        or authorization_seal.get("gate_e_attestation_sha256") != sha_file(GATE_E_FINAL_ATTESTATION)
        or authorization_seal.get("gate_e_reverse_verification_sha256") != sha_file(GATE_E_REVERSE_VERIFICATION)
        or authorization_seal.get("gates_a_d_reverse_verification_sha256") != sha_file(GATE_AD_REVERSE_VERIFICATION)
        or any(authorization_seal.get(key) != 0 for key in (
            "model_weight_loads", "model_forwards", "generation_requests", "optimizer_updates",
            "critic_calls", "teacher_forwards", "endpoint_trajectories",
        ))
        or authorization_seal.get("fresh_host_audit", {}).get("host") != EXPECTED_HOST
        or authorization_seal.get("fresh_host_audit", {}).get("gpu_idle") is not True
        or authorization_seal.get("fresh_host_audit", {}).get("disk_projected_free_bytes", -1) < DISK_GUARD
        or
        gate_e.get("status") != "R3_PROTOCOL197_GATE_E_LOAD_ONLY_FSDP_MEMORY_PASS"
        or gate_e.get("source_qualification_sha256") != sha_file(SOURCE_QUALIFICATION)
        or gate_e.get("source_bindings") != source_qualification.get("execution_source_sha256")
    ):
        raise RuntimeError("Protocol197 exact-model Gate E attestation is absent or changed")
    with __import__("contextlib").redirect_stdout(__import__("io").StringIO()):
        trainer.preflight()
    trainer_preflight = read_json(trainer.PREFLIGHT)
    require_expected_host_audit(trainer_preflight["live_host_audit"])
    if "torch" in sys.modules:
        raise RuntimeError("Protocol197 trainer model-free preflight imported torch")
    record = {
        "status": "R3_PROTOCOL197_MODEL_FREE_TRAINING_PREFLIGHT_PASS",
        "protocol": "Protocol197",
        "created_utc": utc_now(),
        "host": __import__("socket").gethostname(),
        "protocol197_execution_binding_sha256": sha_file(EXECUTION_BINDING),
        "protocol197_authorization_sha256": sha_file(AUTHORIZATION),
        "gates_a_d_reverse_verification_sha256": sha_file(GATE_AD_REVERSE_VERIFICATION),
        "gate_e_reverse_verification_sha256": sha_file(GATE_E_REVERSE_VERIFICATION),
        "training_authorization_reverse_verification_sha256": sha_file(P198_TRAINING_AUTH_REVERSE_VERIFICATION),
        "protocol198_gate_d_preflight_sha256": sha_file(P198_GATE_D_PREFLIGHT),
        "protocol198_pre_model_helper_attestation_sha256": canonical_sha(pre_model),
        "source_bindings": source_bindings(trainer),
        "source_qualification_sha256": sha_file(SOURCE_QUALIFICATION),
        "gate_e_attestation_sha256": sha_file(GATE_E_FINAL_ATTESTATION),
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
    write_new_json(STATUS_ROOT / "protocol197_training_preflight_attestation.json", record)
    return record


def launch_audit() -> dict[str, Any]:
    trainer, _, _ = import_runtime_modules()
    binding, _ = validate_binding_and_authorization(trainer)
    preflight_path = STATUS_ROOT / "protocol197_training_preflight_attestation.json"
    preflight = read_json(preflight_path)
    if (
        preflight.get("status") != "R3_PROTOCOL197_MODEL_FREE_TRAINING_PREFLIGHT_PASS"
        or preflight.get("protocol197_execution_binding_sha256") != sha_file(EXECUTION_BINDING)
        or preflight.get("protocol197_authorization_sha256") != sha_file(AUTHORIZATION)
        or preflight.get("execution_binding_canonical_sha256") != canonical_sha(binding)
    ):
        raise RuntimeError("Protocol197 training preflight evidence changed")
    with __import__("contextlib").redirect_stdout(__import__("io").StringIO()) as captured:
        trainer.launch_audit_only()
    trainer_audit = json.loads(captured.getvalue())
    require_expected_host_audit(trainer_audit["live_host_audit"])
    if trainer_audit.get("optimizer_updates") != 0 or trainer_audit.get("model_loads") != 0:
        raise RuntimeError("Protocol197 immediate training audit is not model-free")
    record = {
        "status": "R3_PROTOCOL197_TRAINING_LAUNCH_AUDIT_PASS",
        "created_utc": utc_now(),
        "trainer_audit": trainer_audit,
        "trainer_audit_canonical_sha256": canonical_sha(trainer_audit),
        "protocol197_authorization_sha256": sha_file(AUTHORIZATION),
        "protocol197_execution_binding_sha256": sha_file(EXECUTION_BINDING),
        "model_loads": 0,
        "model_forwards": 0,
        "generation_requests": 0,
        "optimizer_updates": 0,
        "critic_calls": 0,
        "teacher_forwards": 0,
        "endpoint_trajectories": 0,
    }
    write_new_json(STATUS_ROOT / "protocol197_training_launch_audit.json", record)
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
    env["OMP_NUM_THREADS"] = "1"
    # torchrun forwards this value (or supplies 1 by default); bind the
    # already-qualified effective value explicitly so parent-shell state
    # cannot make the child environment differ from the claim.
    env["TORCH_NCCL_ASYNC_ERROR_HANDLING"] = "1"
    env["PYTORCH_CUDA_ALLOC_CONF"] = "expandable_segments:True"
    env["PYTHONPATH"] = os.pathsep.join(
        (str(REPO_ROOT / "scripts"), str(R3_ROOT / "source"), str(REPO_ROOT / "src"))
    )
    env["CUDA_VISIBLE_DEVICES"] = "0,1,2,3,4,5,6,7"
    if os.environ.get("PYTORCH_ALLOC_CONF"):
        raise RuntimeError("conflicting PYTORCH_ALLOC_CONF is set")
    return env


def seal_source_qualification() -> dict[str, Any]:
    """Create the non-model Gate A-D source/input attestation after exact tests."""

    require_model_free_imports()
    require_absent(SOURCE_QUALIFICATION, AUTHORIZATION, EXECUTION_BINDING, STATUS_ROOT, RUN_ROOT, ENDPOINT_ROOT)
    if GATE_D_TEST_EVIDENCE.is_symlink() or not GATE_D_TEST_EVIDENCE.is_file():
        raise RuntimeError("Gate D exact-source test attestation is absent")
    test_evidence = read_json(GATE_D_TEST_EVIDENCE)
    if (
        test_evidence.get("status") != "R3_PROTOCOL197_GATE_D_EXACT_SOURCE_TESTS_PASS"
        or test_evidence.get("test_count") != test_evidence.get("passed_count", 0) + test_evidence.get("skipped_count", 0)
        or not isinstance(test_evidence.get("skipped_count"), int)
        or test_evidence.get("skipped_count") != 0
        or test_evidence.get("failed_count") != 0
        or not isinstance(test_evidence.get("test_count"), int)
        or test_evidence.get("source_paths") != SOURCE_PATHS
        or test_evidence.get("compile_return_code") != 0
        or test_evidence.get("compile_paths") != list(GATE_D_COMPILE_PATHS)
        or test_evidence.get("supervisor_test_cases") is None
        or test_evidence.get("test_output_sha256") != sha_file(GATE_D_TEST_LOG)
        or test_evidence.get("torchrun_probe_status") != "PROTOCOL197_TORCHRUN_ENVIRONMENT_REGRESSION_PASS"
        or test_evidence.get("torchrun_probe_evidence_sha256") != {
            str(path.relative_to(REPO_ROOT)): sha_file(path) for path in GATE_D_TORCHRUN_PROBE_FILES
        }
    ):
        raise RuntimeError("Gate D exact-source tests are not sealed PASS")

    trainer, _, _ = import_runtime_modules()
    if {"torch", "ray", "transformers", "vllm"}.intersection(sys.modules):
        raise RuntimeError("Protocol197 Gate A-D source qualification imported model/runtime modules")
    head = subprocess.run(
        ["git", "rev-parse", "HEAD"], cwd=REPO_ROOT, check=True, capture_output=True, text=True
    ).stdout.strip()
    branch = subprocess.run(
        ["git", "branch", "--show-current"], cwd=REPO_ROOT, check=True, capture_output=True, text=True
    ).stdout.strip()
    if branch != GITHUB_BRANCH.removeprefix("origin/"):
        raise RuntimeError(f"Protocol197 source qualification must remain on the authorized execution branch: {branch}")
    observed_sources = trainer.execution_source_hashes()
    if set(observed_sources) != set(SOURCE_PATHS):
        raise RuntimeError("Protocol197 source roles differ from the exact source path inventory")
    verify_source_commit_files(head, observed_sources)
    test_source_commit = test_evidence.get("source_commit")
    if not isinstance(test_source_commit, str) or len(test_source_commit) != 40:
        raise RuntimeError("Gate D test attestation lacks an exact source commit")
    test_commit_is_ancestor = subprocess.run(
        ["git", "merge-base", "--is-ancestor", test_source_commit, head],
        cwd=REPO_ROOT,
        check=False,
        capture_output=True,
    )
    if test_commit_is_ancestor.returncode != 0:
        raise RuntimeError("Gate D exact-source test commit is not an ancestor of the qualification commit")
    verify_source_commit_files(test_source_commit, observed_sources)
    gate_b = read_json(GATE_B_EVIDENCE)
    gate_c = read_json(GATE_C_EVIDENCE)
    require_gate_b_c_source_bindings(gate_b, gate_c, observed_sources)
    raw_gate_b = parse_command_json(
        GATE_B_TEST_LOG.read_text(encoding="utf-8"), gate_name="Gate B sealed output"
    )
    raw_gate_c = parse_command_json(
        GATE_C_TEST_LOG.read_text(encoding="utf-8"), gate_name="Gate C sealed output"
    )
    verify_gate_b_c_execution_records(
        gate_b,
        raw_gate_b,
        gate_c,
        raw_gate_c,
        source_commit=test_source_commit,
        runtime_identity=trainer.runtime_identity(),
    )
    if (
        gate_b.get("status") != "R3_PROTOCOL197_8RANK_GLOBAL_BATCH4_GLOO_REHEARSAL_PASS"
        or gate_b.get("raw_output_sha256") != sha_file(GATE_B_TEST_LOG)
        or gate_b.get("execution", {}).get("backend") != "gloo"
        or gate_b.get("execution", {}).get("world_size") != 8
        or gate_b.get("execution", {}).get("cuda_initialized") is not False
        or gate_b.get("execution", {}).get("active_rows") != 4
        or gate_b.get("execution", {}).get("zero_loss_rows") != 4
        or gate_b.get("maximum_gradient_error") != 0.0
        or gate_b.get("maximum_update_error") != 0.0
        or gate_b.get("counters", {}).get("target_model_loads") != 0
        or gate_b.get("counters", {}).get("target_model_forwards") != 0
        or gate_b.get("counters", {}).get("generation_requests") != 0
        or gate_b.get("counters", {}).get("target_optimizer_updates") != 0
        or gate_b.get("counters", {}).get("endpoint_trajectories") != 0
        or gate_c.get("status") != "R3_PROTOCOL197_QWEN3_META_WRAP_TREE_AUDIT_PASS"
        or gate_c.get("raw_output_sha256") != sha_file(GATE_C_TEST_LOG)
        or gate_c.get("model_config_sha256") != "f7c4eadfbbf522470667b797a3c89be2524832d2d599797248dc304fff447c30"
        or gate_c.get("checkpoint_weights_read") is not False
        or gate_c.get("cuda_initialized") is not False
        or gate_c.get("all_parameters_meta") is not True
        or gate_c.get("selected_wrap_class_counts") != {"Qwen3Attention": 36, "Qwen3MLP": 36}
        or gate_c.get("counters", {}).get("model_forwards") != 0
        or gate_c.get("counters", {}).get("generation_requests") != 0
        or gate_c.get("counters", {}).get("optimizer_construction") != 0
        or gate_c.get("counters", {}).get("optimizer_updates") != 0
        or gate_c.get("counters", {}).get("weight_loads") != 0
        or gate_c.get("counters", {}).get("endpoint_trajectories") != 0
        or gate_c.get("counters", {}).get("critic_calls") != 0
        or gate_c.get("counters", {}).get("teacher_forwards") != 0
        or test_evidence.get("source_bindings") != observed_sources
        or test_evidence.get("runtime_identity") != trainer.runtime_identity()
    ):
        raise RuntimeError("Protocol197 Gates B-D evidence does not bind/meet the exact-source contract")
    manifest_path = DATA_DIR / "training_manifest.json"
    jsonl_path = DATA_DIR / "selected19_sft.jsonl"
    endpoint_manifest = REPO_ROOT / "docs/evidence/r3_text_reconstructed_20261002/manifests/paired_n20_endpoint_manifest.json"
    for path in (manifest_path, jsonl_path, trainer.MODEL_INVENTORY, endpoint_manifest):
        if path.is_symlink() or not path.is_file():
            raise RuntimeError(f"Protocol197 frozen input missing or unsafe: {path}")
    observed_input_hashes = {
        "training_manifest_sha256": sha_file(manifest_path),
        "training_jsonl_sha256": sha_file(jsonl_path),
        "model_inventory_sha256": sha_file(trainer.MODEL_INVENTORY),
        "model_config_sha256": "f7c4eadfbbf522470667b797a3c89be2524832d2d599797248dc304fff447c30",
        "endpoint_manifest_sha256": sha_file(endpoint_manifest),
    }
    expected_input_hashes = {
        "training_manifest_sha256": EXPECTED_TRAIN_MANIFEST,
        "training_jsonl_sha256": EXPECTED_TRAIN_JSONL,
        "model_inventory_sha256": EXPECTED_MODEL_INVENTORY,
        "model_config_sha256": "f7c4eadfbbf522470667b797a3c89be2524832d2d599797248dc304fff447c30",
        "endpoint_manifest_sha256": EXPECTED_ENDPOINT_MANIFEST,
    }
    if observed_input_hashes != expected_input_hashes:
        raise RuntimeError(f"Protocol197 frozen input hashes changed: {observed_input_hashes}")
    base = trainer.verify_base_endpoint_evidence()
    protocol193 = verify_protocol193_closed_evidence()
    prior = verify_preserved_prior_evidence()
    model_files = verify_model_inventory_on_disk(trainer)
    inventory_json = read_json(trainer.MODEL_INVENTORY)
    reserve = trainer.storage_estimate(inventory_json)
    host = trainer.live_host_audit()
    require_expected_host_audit(host)
    payload = {
        **source_qualification_identity_fields(head, branch),
        "created_utc": utc_now(),
        **source_qualification_input_fields(
            observed_input_hashes, base, protocol193, prior, trainer.runtime_identity()
        ),
        "execution_source_sha256": observed_sources,
        "source_paths": SOURCE_PATHS,
        "training_config": trainer.TRAINING_CONFIG,
        "prior_closed_evidence_sha256": prior,
        "model_files_verified": model_files,
        "model_file_count": len(model_files),
        "storage_estimate": reserve,
        "gate_d_test_evidence_sha256": sha_file(GATE_D_TEST_EVIDENCE),
        "gate_d_test_evidence": test_evidence,
        "gate_b_evidence_sha256": sha_file(GATE_B_EVIDENCE),
        "gate_c_evidence_sha256": sha_file(GATE_C_EVIDENCE),
        "host_audit": host,
        "training_run_root_absent": True,
        "endpoint_run_root_absent": True,
        "protocol197_authorization_absent": True,
        "protocol197_execution_binding_absent": True,
        "model_weight_loads": 0,
        "model_forwards": 0,
        "generation_requests": 0,
        "optimizer_constructions": 0,
        "optimizer_updates": 0,
        "critic_calls": 0,
        "teacher_forwards": 0,
        "endpoint_trajectories": 0,
    }
    write_new_json(SOURCE_QUALIFICATION, payload)
    return payload


def gate_e_environment(source_qualification_sha256: str) -> dict[str, str]:
    env = safe_job_environment()
    env.update(
        {
            "R3_PROTOCOL197_STAGE": "gate-e-load-only",
            "R3_PROTOCOL197_JOB_ID": JOB_GATE_E,
            "R3_PROTOCOL197_CLAIM_PATH": str(GATE_E_ROOT / f"{JOB_GATE_E}.claim.json"),
            "R3_PROTOCOL197_SOURCE_QUALIFICATION_SHA256": source_qualification_sha256,
            "R3_PROTOCOL197_GATE_E_ROOT": str(GATE_E_ROOT),
        }
    )
    return env


def gate_e_child_argv() -> list[str]:
    """Return the single CLI spelling accepted by the executor parser."""

    return [
        PYTHON,
        "-m",
        "torch.distributed.run",
        "--standalone",
        "--nnodes=1",
        "--nproc_per_node=8",
        "--max_restarts=0",
        str(Path(__file__).resolve()),
        GATE_E_CHILD_MODE,
    ]


def gate_e_preflight_and_dispatch() -> dict[str, Any]:
    """Dispatch the one exact-model, no-forward Gate E load-only probe."""

    require_model_free_imports()
    require_absent(
        GATE_E_ROOT, GATE_E_READY_ATTESTATION, GATE_E_FINAL_ATTESTATION,
        AUTHORIZATION, EXECUTION_BINDING, RUN_ROOT, ENDPOINT_ROOT, STATUS_ROOT,
    )
    trainer, _, supervisor = import_runtime_modules()
    if {"torch", "ray", "transformers", "vllm"}.intersection(sys.modules):
        raise RuntimeError("Protocol197 Gate E parent imported a model/runtime module")
    validate_github_reverse_verification("gates-a-d")
    qualification = verify_source_qualification(trainer)
    prior = verify_protocol193_closed_evidence()
    prior_closed = verify_preserved_prior_evidence()
    source_qualification_sha = sha_file(SOURCE_QUALIFICATION)
    model_files = verify_model_inventory_on_disk(trainer)
    inventory_json = read_json(trainer.MODEL_INVENTORY)
    storage = trainer.storage_estimate(inventory_json)
    fresh = trainer.live_host_audit()
    require_expected_host_audit(fresh)
    tmux_version = subprocess.run(
        ["tmux", "-V"], capture_output=True, text=True, timeout=10, check=False
    )
    if tmux_version.returncode != 0 or supervisor.session_exists("r3_sft_protocol197_gate_e_load_only"):
        raise RuntimeError("Protocol197 Gate E tmux transport preflight failed before the one-shot claim")
    if (
        fresh.get("disk_projected_free_bytes", -1) < DISK_GUARD
        or qualification.get("execution_source_sha256") != trainer.execution_source_hashes()
        or len(model_files) != 12
    ):
        raise RuntimeError("Protocol197 Gate E preflight inputs/host do not satisfy the frozen contract")
    claim_path = GATE_E_ROOT / f"{JOB_GATE_E}.claim.json"
    dispatch_path = GATE_E_ROOT / f"{JOB_GATE_E}.dispatch.json"
    log_path = GATE_E_ROOT / f"{JOB_GATE_E}.stdout_stderr.log"
    session_name = JOB_GATE_E
    argv = gate_e_child_argv()
    environment = gate_e_environment(source_qualification_sha)
    claim_core = {
        "status": GATE_E_CLAIM_STATUS,
        "protocol": "Protocol197",
        "stage": "gate-e-load-only",
        "job_id": JOB_GATE_E,
        "session_name": session_name,
        "argv": argv,
        "cwd": str(REPO_ROOT),
        "environment": environment,
        "environment_sha256": canonical_sha(environment),
        "stdout_stderr_log": str(log_path),
        "supervisor_sha256": sha_file(SUPERVISOR_PATH),
        "dispatch_result_path": str(dispatch_path),
        "source_commit": qualification["source_commit"],
        "source_qualification_sha256": source_qualification_sha,
        "source_bindings": qualification["execution_source_sha256"],
        "model_inventory_sha256": EXPECTED_MODEL_INVENTORY,
        "model_file_inventory_sha256": canonical_sha(model_files),
        "frozen_training_manifest_sha256": EXPECTED_TRAIN_MANIFEST,
        "frozen_training_jsonl_sha256": EXPECTED_TRAIN_JSONL,
        "fresh_host_audit": fresh,
        "storage_estimate": storage,
        "preserved_protocol193_evidence_sha256": prior,
        "preserved_prior_closed_evidence_sha256": prior_closed,
        "allowed_model_actions": ["load_exact_qwen3_8b_weights_on_eight_ranks", "construct_exact_fsdp_wrap_tree"],
        "forbidden_model_actions": ["tokenizer", "dataset_iteration", "forward", "generation", "optimizer", "endpoint", "critic", "teacher"],
        "retry_permitted": False,
        "resume_permitted": False,
    }
    synthetic_rank_environment = {
        **environment,
        "RANK": "0",
        "LOCAL_RANK": "0",
        "WORLD_SIZE": "8",
        "LOCAL_WORLD_SIZE": "8",
        "GROUP_RANK": "0",
        "GROUP_WORLD_SIZE": "1",
        "ROLE_RANK": "0",
        "ROLE_WORLD_SIZE": "8",
        "ROLE_NAME": "default",
        "MASTER_ADDR": "127.0.0.1",
        "MASTER_PORT": "29500",
        "TORCHELASTIC_RESTART_COUNT": "0",
        "TORCHELASTIC_MAX_RESTARTS": "0",
    }
    from r3_protocol197_environment import validate_torchrun_environment

    validate_torchrun_environment(environment, synthetic_rank_environment, world_size=8)
    if len(argv) != 9 or argv[:7] != [
        PYTHON, "-m", "torch.distributed.run", "--standalone", "--nnodes=1",
        "--nproc_per_node=8", "--max_restarts=0",
    ] or argv[7] != str(Path(__file__).resolve()) or argv[8] != GATE_E_CHILD_MODE:
        raise RuntimeError("Protocol197 Gate E command did not pass exact argv preflight")
    if GATE_E_READY_ATTESTATION.exists() or GATE_E_READY_ATTESTATION.is_symlink():
        raise FileExistsError("Protocol197 Gate E READY attestation already exists")
    if GATE_E_ROOT.exists() or GATE_E_ROOT.is_symlink():
        raise FileExistsError("Protocol197 Gate E output root appeared during preflight")
    status_parent = STATUS_ROOT.parent
    if status_parent.is_symlink() or not status_parent.is_dir() or not os.access(status_parent, os.W_OK | os.X_OK):
        raise RuntimeError("Protocol197 Gate E evidence parent is not a writable regular directory")
    scratch_path = status_parent / f".p197_gate_e_write_probe_{os.getpid()}_{time.time_ns()}"
    write_new_bytes(scratch_path, b"protocol197-gate-e-write-probe\n", mode=0o600)
    if scratch_path.read_bytes() != b"protocol197-gate-e-write-probe\n":
        raise RuntimeError("Protocol197 Gate E evidence filesystem write/read probe failed")
    scratch_path.unlink()
    ready = {
        "status": "R3_PROTOCOL197_GATE_E_READY_TO_LOAD",
        "protocol": "Protocol197",
        "created_utc": utc_now(),
        "claim_core_sha256": canonical_sha(claim_core),
        "argv": argv,
        "environment_sha256": canonical_sha(environment),
        "environment": environment,
        "source_qualification_sha256": source_qualification_sha,
        "source_bindings": qualification["execution_source_sha256"],
        "model_inventory_sha256": EXPECTED_MODEL_INVENTORY,
        "model_file_inventory_sha256": canonical_sha(model_files),
        "fresh_host_audit": fresh,
        "storage_estimate": storage,
        "training_root_absent": not RUN_ROOT.exists(),
        "endpoint_root_absent": not ENDPOINT_ROOT.exists(),
        "gate_e_root_absent": not GATE_E_ROOT.exists(),
        "output_filesystem_write_read_probe_pass": True,
        "model_weight_loads": 0,
        "model_forwards": 0,
        "generation_requests": 0,
        "optimizer_constructions": 0,
        "optimizer_updates": 0,
        "critic_calls": 0,
        "teacher_forwards": 0,
        "endpoint_trajectories": 0,
    }
    STATUS_ROOT.mkdir(parents=True, exist_ok=False)
    write_new_json(GATE_E_READY_ATTESTATION, ready)
    claim = {
        **claim_core,
        "ready_attestation_sha256": sha_file(GATE_E_READY_ATTESTATION),
        "created_utc": utc_now(),
    }
    GATE_E_ROOT.mkdir(parents=True, exist_ok=False)
    write_new_json(claim_path, claim, mode=0o600)
    write_new_json(
        GATE_E_ROOT / f"{JOB_GATE_E}.claim_attestation.json",
        {
            "status": GATE_E_CLAIM_ATTESTATION_STATUS,
            "claim_sha256": sha_file(claim_path),
            "source_qualification_sha256": source_qualification_sha,
            "retry_permitted": False,
            "resume_permitted": False,
            "fresh_host_audit": fresh,
        },
    )
    dispatch_record = supervisor.submit_tmux_supervisor(claim_path, SUPERVISOR_PATH)
    return {
        "status": "R3_PROTOCOL197_GATE_E_LOAD_ONLY_DISPATCHED",
        "claim_sha256": sha_file(claim_path),
        "dispatch": dispatch_record,
        "model_file_count": len(model_files),
        "model_weight_loads": 0,
        "model_forwards": 0,
        "generation_requests": 0,
        "optimizer_updates": 0,
        "critic_calls": 0,
        "teacher_forwards": 0,
        "endpoint_trajectories": 0,
    }


def validate_gate_e_ready_attestation(
    claim: dict[str, Any],
    ready: dict[str, Any],
    *,
    source_qualification_sha256: str,
    observed_ready_sha256: str,
) -> None:
    """Validate every pre-load fact against the exact one-shot child claim."""

    claim_core = {
        key: value
        for key, value in claim.items()
        if key not in {"ready_attestation_sha256", "created_utc"}
    }
    zero_counters = (
        "model_weight_loads",
        "model_forwards",
        "generation_requests",
        "optimizer_constructions",
        "optimizer_updates",
        "critic_calls",
        "teacher_forwards",
        "endpoint_trajectories",
    )
    if (
        ready.get("status") != "R3_PROTOCOL197_GATE_E_READY_TO_LOAD"
        or ready.get("claim_core_sha256") != canonical_sha(claim_core)
        or claim.get("ready_attestation_sha256") != observed_ready_sha256
        or ready.get("environment_sha256") != claim.get("environment_sha256")
        or ready.get("environment") != claim.get("environment")
        or ready.get("argv") != claim.get("argv")
        or ready.get("source_qualification_sha256") != source_qualification_sha256
        or ready.get("source_bindings") != claim.get("source_bindings")
        or ready.get("model_inventory_sha256") != claim.get("model_inventory_sha256")
        or ready.get("model_file_inventory_sha256") != claim.get("model_file_inventory_sha256")
        or ready.get("fresh_host_audit") != claim.get("fresh_host_audit")
        or ready.get("storage_estimate") != claim.get("storage_estimate")
        or ready.get("training_root_absent") is not True
        or ready.get("endpoint_root_absent") is not True
        or ready.get("gate_e_root_absent") is not True
        or ready.get("output_filesystem_write_read_probe_pass") is not True
        or any(ready.get(key) != 0 for key in zero_counters)
    ):
        raise RuntimeError("Protocol197 Gate E READY attestation does not bind the exact child claim")


def validate_gate_e_rank_records(
    records: list[dict[str, Any]],
    expected_source_bindings: dict[str, str],
    expected_model_files_sha256: str,
) -> dict[str, Any]:
    if len(records) != 8:
        raise RuntimeError(f"Protocol197 Gate E requires exactly eight rank attestations, observed {len(records)}")
    by_rank = {record.get("rank"): record for record in records}
    if set(by_rank) != set(range(8)):
        raise RuntimeError(f"Protocol197 Gate E rank set mismatch: {sorted(by_rank)}")
    expected_wrap = {
        "qwen3_decoder_layers": 36,
        "qwen3_attention_units": 36,
        "qwen3_mlp_units": 36,
        "wrap_class_names": ["Qwen3Attention", "Qwen3MLP"],
    }
    forbidden_zero_counters = (
        "tokenizer_loads",
        "dataset_iterations",
        "model_forwards",
        "generation_requests",
        "optimizer_constructions",
        "optimizer_updates",
        "critic_calls",
        "teacher_forwards",
        "endpoint_trajectories",
    )
    for rank, record in by_rank.items():
        if (
            record.get("status") != "R3_PROTOCOL197_GATE_E_RANK_LOAD_AND_WRAP_PASS"
            or record.get("rank") != rank
            or record.get("local_rank") != rank
            or record.get("world_size") != 8
            or record.get("device_name") != "NVIDIA GeForce RTX 4090"
            or record.get("model_weight_loads") != 1
            or record.get("fsdp_module_count_including_root") != 73
            or record.get("wrap_inventory") != expected_wrap
            or int(record.get("device_free_after_wrap_bytes", -1)) < GATE_E_MIN_FREE_BYTES
            or record.get("minimum_required_free_bytes") != GATE_E_MIN_FREE_BYTES
            or record.get("training_run_root_absent") is not True
            or record.get("endpoint_run_root_absent") is not True
            or record.get("training_run_started_marker_absent") is not True
            or any(record.get(name) != 0 for name in forbidden_zero_counters)
            or record.get("model_inventory_sha256") != EXPECTED_MODEL_INVENTORY
            or record.get("model_config_sha256") != "f7c4eadfbbf522470667b797a3c89be2524832d2d599797248dc304fff447c30"
            or record.get("source_bindings") != expected_source_bindings
            or record.get("model_files_verified_sha256") != expected_model_files_sha256
        ):
            raise RuntimeError(f"Protocol197 Gate E rank {rank} failed its load-only/memory contract")
    return {
        "rank_count": 8,
        "rank_indices": list(range(8)),
        "minimum_device_free_after_wrap_bytes": min(
            int(record["device_free_after_wrap_bytes"]) for record in by_rank.values()
        ),
        "maximum_device_allocated_after_wrap_bytes": max(
            int(record["device_allocated_after_wrap_bytes"]) for record in by_rank.values()
        ),
        "maximum_device_reserved_after_wrap_bytes": max(
            int(record["device_reserved_after_wrap_bytes"]) for record in by_rank.values()
        ),
        "model_weight_loads": sum(int(record["model_weight_loads"]) for record in by_rank.values()),
        "model_forwards": 0,
        "optimizer_constructions": 0,
        "optimizer_updates": 0,
        "generation_requests": 0,
        "critic_calls": 0,
        "teacher_forwards": 0,
        "endpoint_trajectories": 0,
    }


def require_gate_e_child_claim() -> dict[str, Any]:
    claim_path = GATE_E_ROOT / f"{JOB_GATE_E}.claim.json"
    submission_path = GATE_E_ROOT / f"{JOB_GATE_E}.tmux_submission_attempted.json"
    attestation_path = GATE_E_ROOT / f"{JOB_GATE_E}.claim_attestation.json"
    if os.environ.get("R3_PROTOCOL197_STAGE") != "gate-e-load-only":
        raise RuntimeError("Protocol197 load-only child is outside the exact Gate E stage")
    if os.environ.get("R3_PROTOCOL197_JOB_ID") != JOB_GATE_E:
        raise RuntimeError("Protocol197 load-only child has the wrong one-shot job id")
    if os.environ.get("R3_PROTOCOL197_CLAIM_PATH") != str(claim_path):
        raise RuntimeError("Protocol197 load-only child claim path mismatch")
    if os.environ.get("R3_PROTOCOL197_GATE_E_ROOT") != str(GATE_E_ROOT):
        raise RuntimeError("Protocol197 load-only evidence root mismatch")
    if claim_path.is_symlink() or not claim_path.is_file() or submission_path.is_symlink() or not submission_path.is_file():
        raise RuntimeError("Protocol197 load-only child claim/submission evidence is missing or unsafe")
    claim = read_json(claim_path)
    source_qualification_sha = sha_file(SOURCE_QUALIFICATION)
    expected_argv = gate_e_child_argv()
    if (
        claim.get("status") != GATE_E_CLAIM_STATUS
        or claim.get("argv") != expected_argv
        or claim.get("source_qualification_sha256") != source_qualification_sha
        or claim.get("environment_sha256") != canonical_sha(claim.get("environment"))
        or claim.get("retry_permitted") is not False
        or claim.get("resume_permitted") is not False
    ):
        raise RuntimeError("Protocol197 Gate E claim is not the exact load-only command")
    from r3_protocol197_environment import validate_torchrun_environment

    validate_torchrun_environment(claim.get("environment"), os.environ, world_size=8)
    ready = read_json(GATE_E_READY_ATTESTATION)
    validate_gate_e_ready_attestation(
        claim,
        ready,
        source_qualification_sha256=source_qualification_sha,
        observed_ready_sha256=sha_file(GATE_E_READY_ATTESTATION),
    )
    if claim.get("model_inventory_sha256") != EXPECTED_MODEL_INVENTORY:
        raise RuntimeError("Protocol197 Gate E model inventory binding mismatch")
    attestation = read_json(attestation_path)
    if (
        attestation.get("status") != GATE_E_CLAIM_ATTESTATION_STATUS
        or attestation.get("claim_sha256") != sha_file(claim_path)
        or attestation.get("retry_permitted") is not False
    ):
        raise RuntimeError("Protocol197 Gate E dispatch attestation mismatch")
    return claim


def gate_e_load_only_child() -> None:
    claim = require_gate_e_child_claim()
    import torch
    import torch.distributed as dist
    from torch.distributed.fsdp import FullyShardedDataParallel as FSDP
    from transformers import AutoModelForCausalLM
    import r3_train_sft_protocol197 as trainer
    from terminal_rlsd.r3_model_loading import (
        install_compiled_qwen3_rmsnorm,
        load_and_wrap_qwen3_for_protocol196,
    )

    local_rank = int(os.environ["LOCAL_RANK"])
    rank = int(os.environ["RANK"])
    world_size = int(os.environ["WORLD_SIZE"])
    qualification = verify_source_qualification(trainer)
    if (
        sha_file(SOURCE_QUALIFICATION) != claim["source_qualification_sha256"]
        or qualification.get("execution_source_sha256") != claim.get("source_bindings")
        or sha_file(trainer.MODEL_INVENTORY) != EXPECTED_MODEL_INVENTORY
        or sha_file(trainer.MODEL_DIR / "config.json") != "f7c4eadfbbf522470667b797a3c89be2524832d2d599797248dc304fff447c30"
    ):
        raise RuntimeError("Protocol197 Gate E child source/model binding changed before model load")
    failure_path = GATE_E_ROOT / "rank_attestations" / f"rank{rank}.failure.json"
    attestation_path = GATE_E_ROOT / "rank_attestations" / f"rank{rank}.json"
    initialized = False
    original_norm_forward = None
    try:
        if world_size != 8 or not 0 <= rank < 8 or local_rank != rank:
            raise RuntimeError(f"Protocol197 Gate E requires rank=local_rank in 0..7: {(rank, local_rank, world_size)}")
        torch.cuda.set_device(local_rank)
        dist.init_process_group(backend="nccl")
        initialized = True
        inventory_check: list[dict[str, Any] | None] = [None]
        if rank == 0:
            try:
                observed_model_files = verify_model_inventory_on_disk(trainer)
                inventory_check[0] = {
                    "status": "PASS",
                    "model_files_verified_sha256": canonical_sha(observed_model_files),
                }
            except BaseException as exc:
                inventory_check[0] = {
                    "status": "FAIL",
                    "error_type": type(exc).__name__,
                    "error": str(exc),
                }
        dist.broadcast_object_list(inventory_check, src=0)
        model_file_check = inventory_check[0]
        if (
            not isinstance(model_file_check, dict)
            or model_file_check.get("status") != "PASS"
            or model_file_check.get("model_files_verified_sha256")
            != claim.get("model_file_inventory_sha256")
        ):
            raise RuntimeError(f"Protocol197 Gate E exact model-file revalidation failed: {model_file_check}")
        norm_cls, original_norm_forward, compiled_norm_forward, norm_source_sha = (
            install_compiled_qwen3_rmsnorm(torch)
        )
        fsdp_model, wrap_inventory = load_and_wrap_qwen3_for_protocol196(
            AutoModelForCausalLM,
            trainer.MODEL_DIR,
            torch_module=torch,
            device_id=torch.cuda.current_device(),
        )
        if norm_cls.forward is not compiled_norm_forward:
            raise RuntimeError("Protocol197 Gate E compiled RMSNorm binding changed during model load")
        fsdp_modules = [module for module in fsdp_model.modules() if isinstance(module, FSDP)]
        if len(fsdp_modules) != 73:
            raise RuntimeError(f"Protocol197 Gate E expected root+72 nested FSDP units, observed {len(fsdp_modules)}")
        torch.cuda.synchronize(local_rank)
        dist.barrier()
        free_bytes, total_bytes = torch.cuda.mem_get_info(local_rank)
        device_props = torch.cuda.get_device_properties(local_rank)
        record = {
            "status": "R3_PROTOCOL197_GATE_E_RANK_LOAD_AND_WRAP_PASS",
            "protocol": "Protocol197",
            "rank": rank,
            "local_rank": local_rank,
            "world_size": world_size,
            "host": __import__("socket").gethostname(),
            "device_name": torch.cuda.get_device_name(local_rank),
            "device_total_bytes": int(total_bytes),
            "device_property_total_bytes": int(device_props.total_memory),
            "device_free_after_wrap_bytes": int(free_bytes),
            "device_allocated_after_wrap_bytes": int(torch.cuda.memory_allocated(local_rank)),
            "device_reserved_after_wrap_bytes": int(torch.cuda.memory_reserved(local_rank)),
            "minimum_required_free_bytes": GATE_E_MIN_FREE_BYTES,
            "fsdp_module_count_including_root": len(fsdp_modules),
            "wrap_inventory": wrap_inventory,
            "compiled_rmsnorm": True,
            "compiled_rmsnorm_source_sha256": norm_source_sha,
            "model_inventory_sha256": EXPECTED_MODEL_INVENTORY,
            "model_files_verified_sha256": model_file_check["model_files_verified_sha256"],
            "model_config_sha256": "f7c4eadfbbf522470667b797a3c89be2524832d2d599797248dc304fff447c30",
            "source_commit": claim["source_commit"],
            "source_qualification_sha256": claim["source_qualification_sha256"],
            "source_bindings": claim["source_bindings"],
            "training_run_root_absent": not RUN_ROOT.exists(),
            "endpoint_run_root_absent": not ENDPOINT_ROOT.exists(),
            "training_run_started_marker_absent": not (RUN_ROOT / "RUN_STARTED.json").exists(),
            "model_weight_loads": 1,
            "tokenizer_loads": 0,
            "dataset_iterations": 0,
            "model_forwards": 0,
            "generation_requests": 0,
            "optimizer_constructions": 0,
            "optimizer_updates": 0,
            "critic_calls": 0,
            "teacher_forwards": 0,
            "endpoint_trajectories": 0,
        }
        if not record["training_run_root_absent"] or not record["endpoint_run_root_absent"]:
            raise RuntimeError("Protocol197 Gate E unexpectedly created a training/endpoint root")
        write_new_json(attestation_path, record)
        dist.barrier()
        del fsdp_model
    except BaseException as exc:
        if not failure_path.exists() and not failure_path.is_symlink():
            write_new_json(
                failure_path,
                {
                    "status": "R3_PROTOCOL197_GATE_E_RANK_LOAD_OR_WRAP_FAILED",
                    "rank": rank,
                    "local_rank": local_rank,
                    "world_size": world_size,
                    "error_type": type(exc).__name__,
                    "error": str(exc),
                    "model_weight_loads_may_have_occurred": True,
                    "model_forwards": 0,
                    "generation_requests": 0,
                    "optimizer_constructions": 0,
                    "optimizer_updates": 0,
                    "endpoint_trajectories": 0,
                },
            )
        raise
    finally:
        if original_norm_forward is not None:
            norm_cls.forward = original_norm_forward
        if initialized and dist.is_initialized():
            dist.destroy_process_group()


def gate_e_status() -> dict[str, Any]:
    _, _, supervisor = import_runtime_modules()
    claim_path = GATE_E_ROOT / f"{JOB_GATE_E}.claim.json"
    if not claim_path.is_file() or claim_path.is_symlink():
        return {"status": "NOT_DISPATCHED", "stage": "gate-e-load-only"}
    return {"stage": "gate-e-load-only", "job": supervisor.inspect_claim(claim_path)}


def validate_gate_e_completion() -> dict[str, Any]:
    require_absent(GATE_E_FINAL_ATTESTATION)
    trainer, _, supervisor = import_runtime_modules()
    validate_github_reverse_verification("gates-a-d")
    claim_path = GATE_E_ROOT / f"{JOB_GATE_E}.claim.json"
    dispatch_path = GATE_E_ROOT / f"{JOB_GATE_E}.dispatch.json"
    claim_attestation_path = GATE_E_ROOT / f"{JOB_GATE_E}.claim_attestation.json"
    submission_path = GATE_E_ROOT / f"{JOB_GATE_E}.tmux_submission_attempted.json"
    process_path = GATE_E_ROOT / f"{JOB_GATE_E}.child_process_started.json"
    exit_path = GATE_E_ROOT / f"{JOB_GATE_E}.child_exit.json"
    log_path = GATE_E_ROOT / f"{JOB_GATE_E}.stdout_stderr.log"
    required = (claim_path, dispatch_path, claim_attestation_path, submission_path, process_path, exit_path, log_path)
    if any(path.is_symlink() or not path.is_file() for path in required):
        raise RuntimeError("Protocol197 Gate E one-shot lifecycle evidence is incomplete")

    claim = read_json(claim_path)
    dispatch_record = read_json(dispatch_path)
    claim_attestation = read_json(claim_attestation_path)
    submission = read_json(submission_path)
    child_exit = read_json(exit_path)
    claim_sha = sha_file(claim_path)
    job_status = supervisor.inspect_claim(claim_path)
    if (
        claim.get("status") != "R3_PROTOCOL197_GATE_E_LOAD_ONLY_CLAIMED"
        or claim.get("protocol") != "Protocol197"
        or claim.get("job_id") != JOB_GATE_E
        or claim.get("retry_permitted") is not False
        or claim.get("resume_permitted") is not False
        or dispatch_record.get("status") != "R3_JOB_TMUX_SUBMITTED"
        or dispatch_record.get("claim_sha256") != claim_sha
        or claim_attestation.get("status") != "R3_PROTOCOL197_GATE_E_LOAD_ONLY_DISPATCH_CLAIMED"
        or claim_attestation.get("claim_sha256") != claim_sha
        or submission.get("status") != "R3_JOB_TMUX_SUBMISSION_ATTEMPTED"
        or submission.get("claim_sha256") != claim_sha
        or child_exit.get("status") != "R3_JOB_CHILD_EXITED"
        or child_exit.get("claim_sha256") != claim_sha
        or child_exit.get("return_code") != 0
        or job_status.get("status") != "EXITED_OK"
    ):
        raise RuntimeError(f"Protocol197 Gate E one-shot child did not exit successfully: {job_status}")

    rank_dir = GATE_E_ROOT / "rank_attestations"
    if rank_dir.is_symlink() or not rank_dir.is_dir():
        raise RuntimeError("Protocol197 Gate E rank attestation directory is missing or unsafe")
    rank_files = sorted(rank_dir.glob("rank[0-7].json"))
    failure_files = sorted(rank_dir.glob("rank*.failure.json"))
    if len(rank_files) != 8 or failure_files:
        raise RuntimeError("Protocol197 Gate E requires eight successful rank records and no failure records")
    rank_records = [read_json(path) for path in rank_files]
    qualification = verify_source_qualification(trainer)
    rank_summary = validate_gate_e_rank_records(
        rank_records,
        qualification["execution_source_sha256"],
        claim["model_file_inventory_sha256"],
    )
    source_qualification_sha = sha_file(SOURCE_QUALIFICATION)
    if (
        claim.get("source_qualification_sha256") != source_qualification_sha
        or claim.get("source_commit") != qualification.get("source_commit")
        or claim.get("source_bindings") != trainer.execution_source_hashes()
        or any(
            record.get("source_qualification_sha256") != source_qualification_sha
            or record.get("source_bindings") != qualification.get("execution_source_sha256")
            for record in rank_records
        )
    ):
        raise RuntimeError("Protocol197 Gate E records do not bind the exact qualified source")
    post_model_files = verify_model_inventory_on_disk(trainer)
    post_host = trainer.live_host_audit()
    require_expected_host_audit(post_host)
    protocol193 = verify_protocol193_closed_evidence()
    prior_closed = verify_preserved_prior_evidence()
    if (
        protocol193 != claim.get("preserved_protocol193_evidence_sha256")
        or prior_closed != claim.get("preserved_prior_closed_evidence_sha256")
        or post_host.get("disk_projected_free_bytes", -1) < DISK_GUARD
        or RUN_ROOT.exists()
        or ENDPOINT_ROOT.exists()
        or AUTHORIZATION.exists()
        or EXECUTION_BINDING.exists()
    ):
        raise RuntimeError("Protocol197 Gate E post-load audit detected changed evidence, outputs, or resource guard")
    record = {
        "status": "R3_PROTOCOL197_GATE_E_LOAD_ONLY_FSDP_MEMORY_PASS",
        "protocol": "Protocol197",
        "created_utc": utc_now(),
        "source_commit": qualification["source_commit"],
        "source_qualification_sha256": source_qualification_sha,
        "source_bindings": trainer.execution_source_hashes(),
        "gate_e_claim_sha256": claim_sha,
        "ready_attestation_sha256": sha_file(GATE_E_READY_ATTESTATION),
        "gate_e_dispatch_sha256": sha_file(dispatch_path),
        "gate_e_claim_attestation_sha256": sha_file(claim_attestation_path),
        "gate_e_tmux_submission_sha256": sha_file(submission_path),
        "gate_e_child_process_sha256": sha_file(process_path),
        "gate_e_child_exit_sha256": sha_file(exit_path),
        "gate_e_log_sha256": sha_file(log_path),
        "gate_e_rank_attestations": [
            {"rank": record["rank"], "sha256": sha_file(path)}
            for record, path in zip(sorted(rank_records, key=lambda item: item["rank"]), rank_files, strict=True)
        ],
        "rank_summary": rank_summary,
        "model_inventory_sha256": EXPECTED_MODEL_INVENTORY,
        "model_file_inventory_before_and_after": post_model_files,
        "model_file_inventory_canonical_sha256": canonical_sha(post_model_files),
        "model_config_sha256": "f7c4eadfbbf522470667b797a3c89be2524832d2d599797248dc304fff447c30",
        "pre_load_host_audit": claim["fresh_host_audit"],
        "post_load_host_audit": post_host,
        "disk_free_bytes": post_host["disk_free_bytes"],
        "disk_reserve_bytes": post_host["disk_reserve_bytes"],
        "disk_projected_free_bytes": post_host["disk_projected_free_bytes"],
        "disk_guard_bytes": post_host["disk_guard_bytes"],
        "minimum_device_free_after_wrap_bytes": rank_summary["minimum_device_free_after_wrap_bytes"],
        "device_free_threshold_bytes": GATE_E_MIN_FREE_BYTES,
        "training_run_root_absent": True,
        "endpoint_run_root_absent": True,
        "protocol197_training_authorization_absent": True,
        "protocol197_execution_binding_absent": True,
        "protocol193_immutable_evidence_sha256": protocol193,
        "prior_closed_evidence_sha256": prior_closed,
        "model_weight_loads": 8,
        "tokenizer_loads": 0,
        "dataset_iterations": 0,
        "model_forwards": 0,
        "generation_requests": 0,
        "optimizer_constructions": 0,
        "optimizer_updates": 0,
        "critic_calls": 0,
        "teacher_forwards": 0,
        "endpoint_trajectories": 0,
    }
    write_new_json(GATE_E_FINAL_ATTESTATION, record)
    return record


def require_claimed_child(stage: str) -> dict[str, str]:
    jobs = {
        "training": (JOB_TRAIN, "r3_sft_protocol197_training_seed17", "R3_PROTOCOL197_TRAINING_DISPATCH_CLAIMED"),
        "endpoint": (JOB_ENDPOINT, "r3_sft_protocol197_endpoint_seed17", "R3_PROTOCOL197_ENDPOINT_DISPATCH_CLAIMED"),
    }
    if stage not in jobs:
        raise ValueError(stage)
    job_id, session_name, attestation_status = jobs[stage]
    claim_path = STATUS_ROOT / f"{job_id}.claim.json"
    if (
        os.environ.get("R3_PROTOCOL197_STAGE") != stage
        or os.environ.get("R3_PROTOCOL197_JOB_ID") != job_id
        or os.environ.get("R3_PROTOCOL197_CLAIM_PATH") != str(claim_path)
        or os.environ.get("R3_PROTOCOL197_AUTHORIZATION_SHA256") != sha_file(AUTHORIZATION)
        or os.environ.get("R3_PROTOCOL197_EXECUTION_BINDING_SHA256") != sha_file(EXECUTION_BINDING)
    ):
        raise RuntimeError(f"Protocol197 {stage} requires the exact one-shot dispatched child environment")
    for path in (claim_path, STATUS_ROOT / f"{job_id}.claim_attestation.json", STATUS_ROOT / f"{job_id}.tmux_submission_attempted.json"):
        if path.is_symlink() or not path.is_file():
            raise RuntimeError(f"Protocol197 {stage} child claim evidence is missing or unsafe: {path}")
    claim = read_json(claim_path)
    if (
        claim.get("status") != "R3_JOB_DISPATCH_CLAIMED"
        or claim.get("protocol") != "Protocol197"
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
        raise RuntimeError(f"Protocol197 {stage} claim is not the exact frozen dispatch")
    expected_argv = (
        [
            PYTHON, "-m", "torch.distributed.run", "--standalone", "--nnodes=1",
            "--nproc_per_node=8", "--max_restarts=0", str(Path(__file__).resolve()), "training-child",
        ]
        if stage == "training"
        else [PYTHON, str(Path(__file__).resolve()), "endpoint-child"]
    )
    if claim.get("argv") != expected_argv:
        raise RuntimeError(f"Protocol197 {stage} child argv differs from the frozen one-shot command")
    for key in (
        "R3_PROTOCOL197_STAGE",
        "R3_PROTOCOL197_JOB_ID",
        "R3_PROTOCOL197_CLAIM_PATH",
        "R3_PROTOCOL197_AUTHORIZATION_SHA256",
        "R3_PROTOCOL197_EXECUTION_BINDING_SHA256",
    ):
        if claim.get("environment", {}).get(key) != os.environ.get(key):
            raise RuntimeError(f"Protocol197 {stage} child env does not match its durable claim")
    if (
        claim.get("environment", {}).get("CUDA_VISIBLE_DEVICES") != "0,1,2,3,4,5,6,7"
        or claim.get("environment", {}).get("PYTORCH_CUDA_ALLOC_CONF") != "expandable_segments:True"
        or claim.get("environment", {}).get("PYTHONPATH")
        != os.pathsep.join((str(REPO_ROOT / "scripts"), str(R3_ROOT / "source"), str(REPO_ROOT / "src")))
    ):
        raise RuntimeError(f"Protocol197 {stage} child runtime environment differs from the frozen profile")
    attestation = read_json(STATUS_ROOT / f"{job_id}.claim_attestation.json")
    if (
        attestation.get("status") != attestation_status
        or attestation.get("claim_sha256") != sha_file(claim_path)
        or attestation.get("retry_permitted") is not False
        or attestation.get("resume_permitted") is not False
    ):
        raise RuntimeError(f"Protocol197 {stage} claim attestation mismatch")
    require_expected_host_audit(claim.get("fresh_host_audit", {}))
    require_expected_host_audit(attestation.get("fresh_host_audit", {}))
    if attestation.get("fresh_host_audit") != claim.get("fresh_host_audit"):
        raise RuntimeError(f"Protocol197 {stage} claim audit differs between claim and attestation")
    submission = read_json(STATUS_ROOT / f"{job_id}.tmux_submission_attempted.json")
    if (
        submission.get("status") != "R3_JOB_TMUX_SUBMISSION_ATTEMPTED"
        or submission.get("job_id") != job_id
        or submission.get("claim_sha256") != sha_file(claim_path)
        or submission.get("retry_permitted") is not False
    ):
        raise RuntimeError(f"Protocol197 {stage} tmux submission marker mismatch")
    return {
        "claim_sha256": sha_file(claim_path),
        "claim_attestation_sha256": sha_file(STATUS_ROOT / f"{job_id}.claim_attestation.json"),
        "submission_sha256": sha_file(STATUS_ROOT / f"{job_id}.tmux_submission_attempted.json"),
    }


def build_dispatch_claim(
    *,
    stage: str,
    job_id: str,
    session_name: str,
    argv: list[str],
    cwd: str,
    environment: dict[str, str],
    stdout_stderr_log: str,
    supervisor_sha256: str,
    dispatch_result_path: str,
    authorization_sha256: str,
    execution_binding_sha256: str,
    fresh_host_audit: dict[str, Any],
) -> dict[str, Any]:
    """Single production/test claim producer; callers still O_EXCL+fsync it."""

    if stage not in {"training", "endpoint"}:
        raise ValueError(stage)
    if not job_id.startswith("r3_sft_protocol197_") or not session_name.startswith("r3_sft_protocol197_"):
        raise RuntimeError("Protocol197 dispatch identity is outside its unique namespace")
    if not argv or not all(isinstance(item, str) for item in argv):
        raise RuntimeError("Protocol197 dispatch argv must be a nonempty exact string list")
    if not environment or not all(isinstance(key, str) and isinstance(value, str) for key, value in environment.items()):
        raise RuntimeError("Protocol197 dispatch environment must be an explicit string mapping")
    return {
        "status": "R3_JOB_DISPATCH_CLAIMED",
        "protocol": "Protocol197",
        "stage": stage,
        "job_id": job_id,
        "session_name": session_name,
        "argv": argv,
        "cwd": cwd,
        "environment": environment,
        "environment_sha256": canonical_sha(environment),
        "stdout_stderr_log": stdout_stderr_log,
        "supervisor_sha256": supervisor_sha256,
        "dispatch_result_path": dispatch_result_path,
        "authorization_sha256": authorization_sha256,
        "execution_binding_sha256": execution_binding_sha256,
        "fresh_host_audit": fresh_host_audit,
        "created_utc": utc_now(),
        "retry_permitted": False,
        "resume_permitted": False,
    }


def dispatch(stage: str) -> dict[str, Any]:
    if stage not in {"training", "endpoint"}:
        raise ValueError(stage)
    trainer, endpoint, supervisor = import_runtime_modules()
    validate_binding_and_authorization(trainer)
    if stage == "training":
        if not (STATUS_ROOT / "protocol197_training_preflight_attestation.json").is_file():
            raise RuntimeError("Protocol197 pre-model training preflight is absent")
        require_absent(STATUS_ROOT / "protocol197_training_launch_audit.json")
        launch_audit()
        prepared = protocol198_pre_model_helper(trainer, phase="dispatch")
        spec = prepared["dispatch_spec"]
        fresh = prepared["fresh_host_audit"]
        job_id = spec["job_id"]
        session_name = spec["session_name"]
        argv = spec["argv"]
        cwd = spec["cwd"]
        claim_path = Path(spec["claim_path"])
        result_path = Path(spec["result_path"])
        log_path = Path(spec["log_path"])
        submission_path = Path(spec["submission_path"])
        supervisor_path = Path(spec["supervisor_path"])
        environment = spec["environment"]
        dispatch_status = "R3_PROTOCOL197_TRAINING_DISPATCH_CLAIMED"
    else:
        verify_training_completion(trainer)
        endpoint_preflight = read_json(STATUS_ROOT / "sft_endpoint_preflight.json")
        endpoint_attestation = read_json(STATUS_ROOT / "protocol197_endpoint_preflight_attestation.json")
        if endpoint_preflight.get("status") != "R3_PAIRED_ENDPOINT_MODEL_FREE_PREFLIGHT_PASS":
            raise RuntimeError("Protocol197 frozen SFT endpoint preflight is absent")
        if endpoint_preflight.get("paired_manifest_sha256") != EXPECTED_ENDPOINT_MANIFEST:
            raise RuntimeError("Protocol197 endpoint preflight is bound to another manifest")
        if (
            endpoint_attestation.get("status") != "R3_PROTOCOL197_ENDPOINT_MODEL_FREE_PREFLIGHT_PASS"
            or endpoint_attestation.get("endpoint_preflight_sha256") != sha_file(STATUS_ROOT / "sft_endpoint_preflight.json")
            or endpoint_attestation.get("paired_endpoint_manifest_sha256") != EXPECTED_ENDPOINT_MANIFEST
            or endpoint_attestation.get("training_seal", {}).get("status") != "R3_PROTOCOL197_SFT_15_UPDATES_VALIDATED"
        ):
            raise RuntimeError("Protocol197 endpoint-specific preflight attestation is missing or changed")
        fresh = endpoint.live_host_audit(ENDPOINT_ROOT)
        require_expected_host_audit(fresh)
        job_id = JOB_ENDPOINT
        session_name = "r3_sft_protocol197_endpoint_seed17"
        argv = [PYTHON, str(Path(__file__).resolve()), "endpoint-child"]
        cwd = str(REPO_ROOT)
        claim_path = STATUS_ROOT / f"{job_id}.claim.json"
        result_path = STATUS_ROOT / f"{job_id}.dispatch.json"
        log_path = STATUS_ROOT / f"{job_id}.stdout_stderr.log"
        submission_path = STATUS_ROOT / f"{job_id}.tmux_submission_attempted.json"
        supervisor_path = SUPERVISOR_PATH
        environment = safe_job_environment()
        environment.update(
            {
                "R3_PROTOCOL197_STAGE": stage,
                "R3_PROTOCOL197_JOB_ID": job_id,
                "R3_PROTOCOL197_CLAIM_PATH": str(claim_path),
                "R3_PROTOCOL197_AUTHORIZATION_SHA256": sha_file(AUTHORIZATION),
                "R3_PROTOCOL197_EXECUTION_BINDING_SHA256": sha_file(EXECUTION_BINDING),
            }
        )
        dispatch_status = "R3_PROTOCOL197_ENDPOINT_DISPATCH_CLAIMED"
    require_absent(claim_path, result_path, log_path, submission_path)
    authorization_sha256 = environment["R3_PROTOCOL197_AUTHORIZATION_SHA256"]
    execution_binding_sha256 = environment["R3_PROTOCOL197_EXECUTION_BINDING_SHA256"]
    payload = build_dispatch_claim(
        stage=stage,
        job_id=job_id,
        session_name=session_name,
        argv=argv,
        cwd=cwd,
        environment=environment,
        stdout_stderr_log=str(log_path),
        supervisor_sha256=sha_file(supervisor_path),
        dispatch_result_path=str(result_path),
        authorization_sha256=authorization_sha256,
        execution_binding_sha256=execution_binding_sha256,
        fresh_host_audit=fresh,
    )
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
    record = supervisor.submit_tmux_supervisor(claim_path, supervisor_path)
    return {"status": "R3_PROTOCOL197_JOB_SUBMITTED", "stage": stage, "claim_sha256": sha_file(claim_path), "dispatch": record}


def verify_successful_job(stage: str) -> dict[str, str]:
    jobs = {
        "training": (JOB_TRAIN, "R3_PROTOCOL197_TRAINING_DISPATCH_CLAIMED"),
        "endpoint": (JOB_ENDPOINT, "R3_PROTOCOL197_ENDPOINT_DISPATCH_CLAIMED"),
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
            raise RuntimeError(f"Protocol197 {stage} one-shot completion evidence missing or unsafe: {path}")
    claim = read_json(claim_path)
    dispatch_record = read_json(dispatch_path)
    attestation = read_json(attestation_path)
    submission = read_json(submission_path)
    child_exit = read_json(child_exit_path)
    claim_sha = sha_file(claim_path)
    if (
        claim.get("status") != "R3_JOB_DISPATCH_CLAIMED"
        or claim.get("protocol") != "Protocol197"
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
        raise RuntimeError(f"Protocol197 {stage} job did not complete through its exact successful one-shot claim")
    _, _, supervisor = import_runtime_modules()
    inspected = supervisor.inspect_claim(claim_path)
    if inspected.get("status") != "EXITED_OK":
        raise RuntimeError(f"Protocol197 {stage} supervisor inspection is not EXITED_OK")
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
    import torch
    from transformers import AutoModelForCausalLM
    from terminal_rlsd.r3_model_loading import install_compiled_qwen3_rmsnorm

    Qwen3RMSNorm, original_forward, compiled_forward, norm_source_sha256 = (
        install_compiled_qwen3_rmsnorm(torch)
    )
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
        if not 0 <= rank < 8:
            failures["rank"] = rank
        if os.environ.get("WORLD_SIZE") != "8":
            failures["world_size"] = os.environ.get("WORLD_SIZE")
        if marker.is_symlink() or not marker.is_file():
            failures["run_marker"] = str(marker)
        if any(p.dtype != torch.float32 for p in model.parameters()):
            failures["parameter_dtype"] = sorted({str(p.dtype) for p in model.parameters()})
        if any(not p.requires_grad for p in model.parameters()):
            failures["frozen_parameter"] = True
        if failures:
            evidence = {"status": "R3_PROTOCOL197_MODEL_LOAD_REJECTED", "rank": rank,
                        "layers": layers, "norms": norms, "failures": failures,
                        "optimizer_updates": 0, "generation_requests": 0}
            write_new_json(rank_attestation_dir / f"rank{rank}.failure.json", evidence)
            raise RuntimeError(json.dumps(evidence, sort_keys=True))
        write_new_json(
            rank_attestation_dir / f"rank{rank}.json",
            {
                "status": "R3_PROTOCOL197_MODEL_LOAD_PASS",
                "rank": rank,
                "world_size": 8,
                "model_type": getattr(config, "model_type", None),
                "attention_backend": getattr(config, "_attn_implementation", None),
                "qwen3_decoder_layers": layers,
                "qwen3_rmsnorm_module_count": norms,
                "structure": structure,
                "compiled_rmsnorm": True,
                "compiled_rmsnorm_source_sha256": norm_source_sha256,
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
            raise RuntimeError(f"Protocol197 training evidence missing or unsafe: {path}")
    started, complete, export = (read_json(started_path), read_json(complete_path), read_json(export_path))
    base_evidence = trainer.verify_base_endpoint_evidence()
    updates = [json.loads(line) for line in metrics_path.read_text(encoding="utf-8").splitlines() if line]
    rank_dir = STATUS_ROOT / "model_load_attestations"
    rank_paths = [rank_dir / f"rank{rank}.json" for rank in range(8)]
    rank_failures = list(rank_dir.glob("rank*.failure.json")) if rank_dir.is_dir() else []
    if (
        rank_dir.is_symlink()
        or not rank_dir.is_dir()
        or any(path.is_symlink() or not path.is_file() for path in rank_paths)
        or rank_failures
    ):
        raise RuntimeError("Protocol197 training requires exactly eight successful fresh model-load attestations")
    rank_attestations = [read_json(path) for path in rank_paths]
    if any(
        row.get("status") != "R3_PROTOCOL197_MODEL_LOAD_PASS"
        or row.get("rank") != rank
        or row.get("world_size") != 8
        or row.get("model_config_sha256") != "f7c4eadfbbf522470667b797a3c89be2524832d2d599797248dc304fff447c30"
        or row.get("optimizer_updates") != 0
        or row.get("generation_requests") != 0
        for rank, row in enumerate(rank_attestations)
    ):
        raise RuntimeError("Protocol197 rank-local model-load attestations do not match the eight-rank contract")
    if (
        started.get("seed") != 17
        or started.get("world_size") != 8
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
        or sum(int(row.get("distributed_zero_loss_pad_rows", -1)) for row in updates) != 63
        or any(row.get("protocol197_added_zero_loss_ranks") != 4 for row in updates)
        or any(row.get("event") != "optimizer_update_complete" for row in updates)
        or any(row.get("optimizer_updates") != row.get("update") for row in updates)
        or any(not math.isfinite(float(row.get("mean_action_token_loss", float("nan")))) for row in updates)
        or complete != {**export, "status": "R3_SFT_15_UPDATES_COMPLETE"}
        or export.get("training_manifest_sha256") != EXPECTED_TRAIN_MANIFEST
        or export.get("training_jsonl_sha256") != EXPECTED_TRAIN_JSONL
        or export.get("base_model_inventory_sha256") != EXPECTED_MODEL_INVENTORY
        or export.get("base_model_config_sha256") != "f7c4eadfbbf522470667b797a3c89be2524832d2d599797248dc304fff447c30"
        or export.get("protocol197_execution_manifest_sha256") != sha_file(DATA_DIR / "execution_manifest_protocol197.json")
        or export.get("model_calls") != 0
        or export.get("generation_requests") != 0
        or export.get("critic_calls") != 0
        or export.get("teacher_forwards") != 0
    ):
        raise RuntimeError("Protocol197 training does not satisfy the exact 15-update/U15 completion contract")
    return {
        "status": "R3_PROTOCOL197_SFT_15_UPDATES_VALIDATED",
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
        "rank_model_load_attestations": {
            "count": len(rank_attestations),
            "sha256": {f"rank{rank}": sha_file(path) for rank, path in enumerate(rank_paths)},
        },
    }


def endpoint_preflight() -> dict[str, Any]:
    trainer, endpoint, _ = import_runtime_modules()
    validate_binding_and_authorization(trainer)
    training_seal = verify_training_completion(trainer)
    if ENDPOINT_ROOT.exists() or ENDPOINT_ROOT.is_symlink():
        raise FileExistsError("Protocol197 endpoint root already exists; no retry/resume")
    _, manifest, _, _, report, report_path = endpoint.build_preflight("SFT", perform_adapter_probe=False)
    if (
        manifest.get("evaluation", {}).get("trajectory_count") != 40
        or sha_file(endpoint.PAIRED_MANIFEST) != EXPECTED_ENDPOINT_MANIFEST
        or report.get("target_trajectories") != 40
        or report.get("optimizer_updates") != 0
        or report.get("critic_calls") != 0
        or report.get("teacher_forwards") != 0
    ):
        raise RuntimeError("Protocol197 SFT endpoint model-free preflight failed")
    require_expected_host_audit(report["fresh_host_audit"])
    write_new_json(report_path, report)
    record = {
        "status": "R3_PROTOCOL197_ENDPOINT_MODEL_FREE_PREFLIGHT_PASS",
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
    write_new_json(STATUS_ROOT / "protocol197_endpoint_preflight_attestation.json", record)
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
        raise RuntimeError("Protocol197 paired endpoint requires exactly 40 canonical rows in both conditions")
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
        raise RuntimeError("Protocol197 SFT endpoint contains duplicate paired identities")
    result = {
        "status": "R3_PROTOCOL197_SELECTED19_SFT_ENDPOINT_COMPLETE",
        "protocol": "Protocol197",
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
    write_new_json(STATUS_ROOT / "protocol197_result_pack.json", result)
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


def main(argv: list[str] | None = None) -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument(
        "mode",
        choices=(
            "gate-b-gloo-rehearsal",
            "gate-c-meta-audit",
            "gate-d-tests",
            "seal-source-qualification",
            "create-github-reverse-verification",
            "confirm-github-reverse-verification",
            "gate-e-preflight",
            GATE_E_CHILD_MODE,
            "gate-e-status",
            "gate-e-validate",
            "seal-training-authorization",
            "preflight",
            "launch-audit",
            "dispatch-training",
            "training-child",
            "training-status",
            "training-validate",
            "endpoint-preflight",
            "dispatch-endpoint",
            "endpoint-child",
            "endpoint-status",
            "seal-endpoint",
        ),
    )
    parser.add_argument("stage", nargs="?", choices=tuple(GITHUB_REVERSE_FILE_SETS))
    args = parser.parse_args(argv)
    if args.mode == "gate-b-gloo-rehearsal":
        result = run_gate_b_cpu_gloo_rehearsal()
    elif args.mode == "gate-c-meta-audit":
        result = run_gate_c_qwen3_meta_audit()
    elif args.mode == "gate-d-tests":
        result = run_gate_d_exact_source_tests()
    elif args.mode == "seal-source-qualification":
        result = seal_source_qualification()
    elif args.mode == "create-github-reverse-verification":
        if args.stage is None:
            parser.error("create-github-reverse-verification requires a stage")
        result = create_github_reverse_verification(args.stage)
    elif args.mode == "confirm-github-reverse-verification":
        if args.stage is None:
            parser.error("confirm-github-reverse-verification requires a stage")
        result = confirm_github_reverse_verification_commit(args.stage)
    elif args.mode == "gate-e-preflight":
        result = gate_e_preflight_and_dispatch()
    elif args.mode == GATE_E_CHILD_MODE:
        gate_e_load_only_child()
        return
    elif args.mode == "gate-e-status":
        result = gate_e_status()
    elif args.mode == "gate-e-validate":
        result = validate_gate_e_completion()
    elif args.mode == "seal-training-authorization":
        result = seal_training_authorization()
    elif args.mode == "preflight":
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
