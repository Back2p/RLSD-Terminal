#!/usr/bin/env python3
"""One-shot Protocol194 runner for the frozen selected19 R3 SFT diagnostic.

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
STATUS_ROOT = R3_ROOT / "status_protocol194_20261007"
RUN_ROOT = R3_ROOT / "runs/sft_protocol194_selected19_seed17_3epoch"
ENDPOINT_ROOT = R3_ROOT / "runs/endpoint_sft_protocol194_u15_seed17_eval40"
GATE_E_ROOT = STATUS_ROOT / "gate_e_model_load_only"
EXECUTION_BINDING = REPO_ROOT / "docs/evidence/r3_text_reconstructed_20261002/status/protocol194_20261007/execution_manifest_protocol194.json"
AUTHORIZATION = REPO_ROOT / "docs/evidence/r3_text_reconstructed_20261002/status/protocol194_20261007/R3_PROTOCOL194_MODEL_CALL_AUTHORIZED.json"
PROTOCOL_DOC = REPO_ROOT / "docs/194_R3_SELECTED19_SFT_8RANK_MEMORY_RECOVERY.md"
TRAINER_PATH = REPO_ROOT / "scripts/r3_train_sft_protocol194.py"
ENDPOINT_WRAPPER_PATH = REPO_ROOT / "scripts/r3_eval_endpoint_protocol194.py"
SUPERVISOR_PATH = REPO_ROOT / "scripts/r3_sft_job_supervisor_protocol194.py"
SOURCE_QUALIFICATION = REPO_ROOT / "docs/evidence/r3_text_reconstructed_20261002/status/protocol194_20261007/qualification/source_qualification_v3.json"
GATE_D_TEST_EVIDENCE = REPO_ROOT / "docs/evidence/r3_text_reconstructed_20261002/status/protocol194_20261007/qualification/gate_d_exact_source_test_attestation_v3.json"
GATE_D_TEST_LOG = REPO_ROOT / "docs/evidence/r3_text_reconstructed_20261002/status/protocol194_20261007/qualification/gate_d_exact_source_test_output_v3.txt"
GATE_E_FINAL_ATTESTATION = REPO_ROOT / "docs/evidence/r3_text_reconstructed_20261002/status/protocol194_20261007/qualification/gate_e_model_load_only_attestation.json"
GATE_B_EVIDENCE = REPO_ROOT / "docs/evidence/r3_text_reconstructed_20261002/status/protocol194_20261007/qualification/gate_b_8rank_cpu_gloo_rehearsal.json"
GATE_C_EVIDENCE = REPO_ROOT / "docs/evidence/r3_text_reconstructed_20261002/status/protocol194_20261007/qualification/gate_c_qwen3_meta_wrap_audit_final_source.json"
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
JOB_TRAIN = "r3_sft_protocol194_training_seed17"
JOB_ENDPOINT = "r3_sft_protocol194_endpoint_seed17"
JOB_GATE_E = "r3_sft_protocol194_gate_e_load_only"
GATE_E_CLAIM_STATUS = "R3_PROTOCOL194_GATE_E_LOAD_ONLY_CLAIMED"
GATE_E_CLAIM_ATTESTATION_STATUS = "R3_PROTOCOL194_GATE_E_LOAD_ONLY_DISPATCH_CLAIMED"
GATE_E_CHILD_MODE = "gate-e-load-only-child"
EXPECTED_HOST = "lh4090-node031"
GATE_E_MIN_FREE_BYTES = 6 * 1024**3
SOURCE_PATHS = {
    "materializer": "scripts/r3_materialize_sft_data.py",
    "selective_logits": "scripts/r3_sft_selective_logits.py",
    "run_root_claim": "scripts/r3_sft_run_root.py",
    "trainer": "scripts/r3_train_sft_protocol194.py",
    "serializer": "src/terminal_rlsd/r3_sft.py",
    "distributed_batch": "src/terminal_rlsd/r3_distributed_batch.py",
    "fsdp_wrap_policy": "src/terminal_rlsd/r3_fsdp_wrap.py",
    "model_loading": "src/terminal_rlsd/r3_model_loading.py",
    "provenance_validator": "src/terminal_rlsd/provenance.py",
    "endpoint_wrapper": "scripts/r3_eval_endpoint_protocol194.py",
    "job_supervisor": "scripts/r3_sft_job_supervisor_protocol194.py",
    "protocol194_document": "docs/194_R3_SELECTED19_SFT_8RANK_MEMORY_RECOVERY.md",
    "protocol194_executor": "scripts/r3_protocol194_executor.py",
    "rehearsal": "scripts/r3_protocol194_batch_padding_rehearsal.py",
    "meta_wrap_audit": "scripts/r3_protocol194_qwen3_meta_wrap_audit.py",
    "structure_validator": "scripts/r3_qwen3_structure_candidate.py",
    "distributed_batch_tests": "tests/test_r3_protocol194_distributed_batch.py",
    "fsdp_wrap_tests": "tests/test_r3_protocol194_fsdp_wrap.py",
    "model_loading_tests": "tests/test_r3_protocol194_model_loading.py",
    "scientific_parity_tests": "tests/test_r3_protocol194_scientific_parity.py",
    "gate_e_tests": "tests/test_r3_protocol194_gate_e.py",
}
GATE_D_COMPILE_PATHS = (
    "scripts/r3_protocol194_executor.py",
    "scripts/r3_train_sft_protocol194.py",
    "scripts/r3_sft_job_supervisor_protocol194.py",
    "scripts/r3_eval_endpoint_protocol194.py",
    "scripts/r3_protocol194_qwen3_meta_wrap_audit.py",
    "scripts/r3_protocol194_batch_padding_rehearsal.py",
    "scripts/r3_qwen3_structure_candidate.py",
    "src/terminal_rlsd/r3_fsdp_wrap.py",
    "src/terminal_rlsd/r3_model_loading.py",
    "src/terminal_rlsd/r3_distributed_batch.py",
    "src/terminal_rlsd/r3_sft.py",
    "src/terminal_rlsd/provenance.py",
    "tests/test_r3_protocol194_distributed_batch.py",
    "tests/test_r3_protocol194_fsdp_wrap.py",
    "tests/test_r3_protocol194_gate_e.py",
    "tests/test_r3_protocol194_model_loading.py",
    "tests/test_r3_protocol194_scientific_parity.py",
)
PROTOCOL193_IMMUTABLE_SHA256 = {
    "claim": "43cc337b5b2fc1239b43324feeb8d9ab0f2a02bed7657b0a4e02b76c1a6e0295",
    "run_started": "f8465682159a1fe0b810db319d35388416510eeed8d8afee2ca2b6a454b05c04",
    "failure_log": "90939c610f3757efd70ed8b7872dbb1363f70c388bfa5034973f535620234a95",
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


def require_absent(*paths: Path) -> None:
    present = [str(path) for path in paths if path.exists() or path.is_symlink()]
    if present:
        raise FileExistsError(f"Protocol194 one-shot paths must remain absent: {present}")


def require_expected_host_audit(audit: dict[str, Any]) -> None:
    if audit.get("host") != EXPECTED_HOST or audit.get("gpu_idle") is not True:
        raise RuntimeError(f"Protocol194 requires an idle audited host {EXPECTED_HOST}: {audit}")
    if int(audit.get("disk_projected_free_bytes", -1)) < DISK_GUARD:
        raise RuntimeError(f"Protocol194 1.1 TB disk guard failed: {audit}")
    if audit.get("related_processes"):
        raise RuntimeError(f"Protocol194 related process audit is not empty: {audit}")
    gpus = audit.get("gpus")
    if not isinstance(gpus, list) or len(gpus) != 8 or sorted(item.get("index", -1) for item in gpus) != list(range(8)) or any(
        item.get("memory_used_mib") != 0 or item.get("utilization_percent", DISK_GUARD) > 5
        for item in gpus
    ):
        raise RuntimeError(f"Protocol194 requires 8 idle RTX4090 devices: {audit}")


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


def verify_source_commit_files(source_commit: str, source_hashes: dict[str, str]) -> None:
    for name, relative_path in SOURCE_PATHS.items():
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
        "scripts/r3_protocol194_batch_padding_rehearsal.py": source_hashes["rehearsal"],
        "src/terminal_rlsd/r3_distributed_batch.py": source_hashes["distributed_batch"],
        "src/terminal_rlsd/r3_sft.py": source_hashes["serializer"],
        "src/terminal_rlsd/provenance.py": source_hashes["provenance_validator"],
    }
    expected_gate_c = {
        "audit_script": source_hashes["meta_wrap_audit"],
        "fsdp_wrap_policy": source_hashes["fsdp_wrap_policy"],
    }
    if gate_b.get("source_sha256") != expected_gate_b:
        raise RuntimeError("Protocol194 Gate B did not bind the exact rehearsal/gradient sources")
    if gate_c.get("source_sha256") != expected_gate_c:
        raise RuntimeError("Protocol194 Gate C did not bind the exact meta-audit/wrap sources")


def parse_unittest_summary(output: str, returncode: int) -> int:
    import re

    match = re.search(r"^Ran ([0-9]+) tests? in [^\r\n]+$", output, flags=re.MULTILINE)
    if returncode != 0 or match is None or "\nOK\n" not in f"\n{output}\n" or "FAILED" in output:
        raise RuntimeError("Protocol194 exact-source unittest suite did not produce a clean PASS")
    return int(match.group(1))


def run_gate_d_exact_source_tests() -> dict[str, Any]:
    require_model_free_imports()
    if GATE_D_TEST_EVIDENCE.exists() or GATE_D_TEST_LOG.exists():
        raise FileExistsError("Protocol194 Gate D test evidence already exists; will not overwrite")
    trainer, _, _ = import_runtime_modules()
    if {"torch", "ray", "transformers", "vllm"}.intersection(sys.modules):
        raise RuntimeError("Protocol194 Gate D parent imported model/runtime modules")
    before = trainer.execution_source_hashes()
    if set(before) != set(SOURCE_PATHS):
        raise RuntimeError("Protocol194 Gate D source map is incomplete")
    command = [
        PYTHON,
        "-m",
        "unittest",
        "discover",
        "-s",
        "tests",
        "-p",
        "test_r3_protocol194*.py",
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
        write_new_bytes(GATE_D_TEST_LOG, failure_log)
        raise RuntimeError("Protocol194 pinned exact-source py_compile failed; output preserved")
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
    count = parse_unittest_summary(suite_output, result.returncode)
    output = "=== PINNED PY_COMPILE ===\n" + compile_output + "\n=== PINNED UNITTEST ===\n" + suite_output
    after = trainer.execution_source_hashes()
    if before != after:
        raise RuntimeError("Protocol194 source bytes changed while Gate D tests were running")
    require_model_free_imports()
    head = subprocess.run(
        ["git", "rev-parse", "HEAD"], cwd=REPO_ROOT, check=True, capture_output=True, text=True
    ).stdout.strip()
    log_bytes = output.encode("utf-8")
    write_new_bytes(GATE_D_TEST_LOG, log_bytes)
    evidence = {
        "status": "R3_PROTOCOL194_GATE_D_EXACT_SOURCE_TESTS_PASS",
        "protocol": "Protocol194",
        "source_commit": head,
        "source_bindings": after,
        "source_paths": SOURCE_PATHS,
        "test_command": command,
        "compile_command": compile_command,
        "compile_return_code": compile_result.returncode,
        "compile_paths": list(GATE_D_COMPILE_PATHS),
        "runtime_identity": trainer.runtime_identity(),
        "test_count": count,
        "passed_count": count,
        "failed_count": 0,
        "return_code": result.returncode,
        "test_output_path": str(GATE_D_TEST_LOG.relative_to(REPO_ROOT)),
        "test_output_sha256": sha_bytes(log_bytes),
        "model_weight_loads": 0,
        "model_forwards": 0,
        "generation_requests": 0,
        "optimizer_updates": 0,
        "critic_calls": 0,
        "teacher_forwards": 0,
        "endpoint_trajectories": 0,
    }
    write_new_json(GATE_D_TEST_EVIDENCE, evidence)
    return evidence


def source_qualification_identity_fields(source_commit: str, source_branch: str) -> dict[str, str]:
    return {
        "status": "R3_PROTOCOL194_GATES_A_D_SOURCE_QUALIFICATION_PASS",
        "protocol": "Protocol194",
        "base_commit": BASE_COMMIT,
        "source_commit": source_commit,
        "source_branch": source_branch,
    }


def validate_source_qualification_identity(qualification: dict[str, Any]) -> str:
    source_commit = qualification.get("source_commit")
    source_branch = qualification.get("source_branch")
    if not isinstance(source_commit, str) or len(source_commit) != 40:
        raise RuntimeError("Protocol194 source qualification has no exact source commit")
    expected = source_qualification_identity_fields(source_commit, "research/r3-text-reconstructed-prep")
    if any(qualification.get(key) != value for key, value in expected.items()):
        raise RuntimeError("Protocol194 source qualification identity mismatch")
    return source_commit


def source_qualification_input_fields(
    frozen_input_sha256: dict[str, str],
    base_endpoint_evidence_sha256: dict[str, str],
    protocol193_immutable_evidence_sha256: dict[str, str],
    runtime_identity: dict[str, Any],
) -> dict[str, Any]:
    return {
        "frozen_input_sha256": frozen_input_sha256,
        "base_endpoint_evidence_sha256": base_endpoint_evidence_sha256,
        "protocol193_immutable_evidence_sha256": protocol193_immutable_evidence_sha256,
        "runtime_identity": runtime_identity,
    }


def validate_source_qualification_input_fields(
    qualification: dict[str, Any], expected_fields: dict[str, Any]
) -> None:
    if any(qualification.get(key) != value for key, value in expected_fields.items()):
        raise RuntimeError("Protocol194 source qualification no longer matches frozen inputs/runtime")


def verify_source_qualification(trainer: Any) -> dict[str, Any]:
    qualification = read_json(SOURCE_QUALIFICATION)
    observed_sources = trainer.execution_source_hashes()
    if set(observed_sources) != set(SOURCE_PATHS):
        raise RuntimeError("Protocol194 source hash map roles differ from the frozen source inventory")
    source_commit = validate_source_qualification_identity(qualification)
    if qualification.get("execution_source_sha256") != observed_sources:
        raise RuntimeError("Protocol194 sources changed after qualification")
    if qualification.get("source_paths") != SOURCE_PATHS:
        raise RuntimeError("Protocol194 source path inventory changed after qualification")
    if qualification.get("training_config") != trainer.TRAINING_CONFIG:
        raise RuntimeError("Protocol194 training science config changed after qualification")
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
        raise RuntimeError("qualified Protocol194 source commit is not an ancestor of current checkout")
    verify_source_commit_files(source_commit, observed_sources)
    return qualification


def import_runtime_modules():
    sys.path.insert(0, str(REPO_ROOT / "scripts"))
    try:
        trainer = importlib.import_module("r3_train_sft_protocol194")
        endpoint = importlib.import_module("r3_eval_endpoint_protocol194")
        supervisor = importlib.import_module("r3_sft_job_supervisor_protocol194")
    finally:
        sys.path.remove(str(REPO_ROOT / "scripts"))
    configure_modules(trainer, endpoint)
    return trainer, endpoint, supervisor


def configure_modules(trainer: Any, endpoint: Any) -> None:
    trainer.PROJECT_ROOT = REPO_ROOT
    trainer.RUN_DIR = RUN_ROOT
    trainer.PROTOCOL194_EXECUTION_MANIFEST = DATA_DIR / "execution_manifest_protocol194.json"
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
        "status": "R3_PROTOCOL194_EXECUTION_BINDING_FROZEN",
        "protocol": "Protocol194",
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
        raise RuntimeError("Protocol194 execution binding differs from committed frozen inputs/source/roots")
    trainer_binding_path = DATA_DIR / "execution_manifest_protocol194.json"
    trainer_binding = read_json(trainer_binding_path)
    if trainer_binding != binding or sha_file(trainer_binding_path) != sha_file(EXECUTION_BINDING):
        raise RuntimeError("server training-data binding is not byte-identical to the committed Protocol194 binding")
    expected_auth = {
        "status": "R3_PROTOCOL194_MODEL_CALL_AUTHORIZED",
        "protocol": "Protocol194",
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
        raise RuntimeError("Protocol194 authorization does not exactly match the one-run scope")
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
    return {
        "protocol187_attempt05_run_started_sha256": sha_file(attempt05),
        "protocol189_attestation_sha256": sha_file(p189),
        "protocol193_immutable_evidence_sha256": verify_protocol193_closed_evidence(),
    }


def require_model_free_imports() -> None:
    blocked = {"torch", "ray", "transformers", "vllm"}.intersection(sys.modules)
    if blocked:
        raise RuntimeError(f"model/runtime imports occurred before the Protocol194 dispatch boundary: {sorted(blocked)}")


def training_preflight() -> dict[str, Any]:
    require_model_free_imports()
    require_absent(
        RUN_ROOT,
        ENDPOINT_ROOT,
        STATUS_ROOT / "training_preflight.json",
        STATUS_ROOT / "protocol194_training_preflight_attestation.json",
        STATUS_ROOT / "protocol194_training_launch_audit.json",
        STATUS_ROOT / f"{JOB_TRAIN}.claim.json",
    )
    if STATUS_ROOT.is_symlink() or not STATUS_ROOT.is_dir():
        raise RuntimeError("Protocol194 status root must exist as a regular directory after Gate E")
    prior = verify_preserved_prior_evidence()
    trainer, _, _ = import_runtime_modules()
    binding, authorization = validate_binding_and_authorization(trainer)
    source_qualification = verify_source_qualification(trainer)
    gate_e = read_json(GATE_E_FINAL_ATTESTATION)
    if (
        gate_e.get("status") != "R3_PROTOCOL194_GATE_E_LOAD_ONLY_FSDP_MEMORY_PASS"
        or gate_e.get("source_qualification_sha256") != sha_file(SOURCE_QUALIFICATION)
        or gate_e.get("source_bindings") != source_qualification.get("execution_source_sha256")
    ):
        raise RuntimeError("Protocol194 exact-model Gate E attestation is absent or changed")
    with __import__("contextlib").redirect_stdout(__import__("io").StringIO()):
        trainer.preflight()
    trainer_preflight = read_json(trainer.PREFLIGHT)
    require_expected_host_audit(trainer_preflight["live_host_audit"])
    if "torch" in sys.modules:
        raise RuntimeError("Protocol194 trainer model-free preflight imported torch")
    record = {
        "status": "R3_PROTOCOL194_MODEL_FREE_TRAINING_PREFLIGHT_PASS",
        "protocol": "Protocol194",
        "created_utc": utc_now(),
        "host": __import__("socket").gethostname(),
        "protocol194_execution_binding_sha256": sha_file(EXECUTION_BINDING),
        "protocol194_authorization_sha256": sha_file(AUTHORIZATION),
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
    write_new_json(STATUS_ROOT / "protocol194_training_preflight_attestation.json", record)
    return record


def launch_audit() -> dict[str, Any]:
    trainer, _, _ = import_runtime_modules()
    binding, _ = validate_binding_and_authorization(trainer)
    preflight_path = STATUS_ROOT / "protocol194_training_preflight_attestation.json"
    preflight = read_json(preflight_path)
    if (
        preflight.get("status") != "R3_PROTOCOL194_MODEL_FREE_TRAINING_PREFLIGHT_PASS"
        or preflight.get("protocol194_execution_binding_sha256") != sha_file(EXECUTION_BINDING)
        or preflight.get("protocol194_authorization_sha256") != sha_file(AUTHORIZATION)
        or preflight.get("execution_binding_canonical_sha256") != canonical_sha(binding)
    ):
        raise RuntimeError("Protocol194 training preflight evidence changed")
    with __import__("contextlib").redirect_stdout(__import__("io").StringIO()) as captured:
        trainer.launch_audit_only()
    trainer_audit = json.loads(captured.getvalue())
    require_expected_host_audit(trainer_audit["live_host_audit"])
    if trainer_audit.get("optimizer_updates") != 0 or trainer_audit.get("model_loads") != 0:
        raise RuntimeError("Protocol194 immediate training audit is not model-free")
    record = {
        "status": "R3_PROTOCOL194_TRAINING_LAUNCH_AUDIT_PASS",
        "created_utc": utc_now(),
        "trainer_audit": trainer_audit,
        "trainer_audit_canonical_sha256": canonical_sha(trainer_audit),
        "protocol194_authorization_sha256": sha_file(AUTHORIZATION),
        "protocol194_execution_binding_sha256": sha_file(EXECUTION_BINDING),
        "model_loads": 0,
        "model_forwards": 0,
        "generation_requests": 0,
        "optimizer_updates": 0,
        "critic_calls": 0,
        "teacher_forwards": 0,
        "endpoint_trajectories": 0,
    }
    write_new_json(STATUS_ROOT / "protocol194_training_launch_audit.json", record)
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
        test_evidence.get("status") != "R3_PROTOCOL194_GATE_D_EXACT_SOURCE_TESTS_PASS"
        or test_evidence.get("test_count") != test_evidence.get("passed_count")
        or test_evidence.get("failed_count") != 0
        or not isinstance(test_evidence.get("test_count"), int)
        or test_evidence.get("source_paths") != SOURCE_PATHS
        or test_evidence.get("compile_return_code") != 0
        or test_evidence.get("compile_paths") != list(GATE_D_COMPILE_PATHS)
        or test_evidence.get("test_output_sha256") != sha_file(GATE_D_TEST_LOG)
    ):
        raise RuntimeError("Gate D exact-source tests are not sealed PASS")

    trainer, _, _ = import_runtime_modules()
    if {"torch", "ray", "transformers", "vllm"}.intersection(sys.modules):
        raise RuntimeError("Protocol194 Gate A-D source qualification imported model/runtime modules")
    head = subprocess.run(
        ["git", "rev-parse", "HEAD"], cwd=REPO_ROOT, check=True, capture_output=True, text=True
    ).stdout.strip()
    branch = subprocess.run(
        ["git", "branch", "--show-current"], cwd=REPO_ROOT, check=True, capture_output=True, text=True
    ).stdout.strip()
    if branch != "research/r3-text-reconstructed-prep":
        raise RuntimeError(f"Protocol194 source qualification must remain on the prep branch: {branch}")
    observed_sources = trainer.execution_source_hashes()
    if set(observed_sources) != set(SOURCE_PATHS):
        raise RuntimeError("Protocol194 source roles differ from the exact source path inventory")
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
    if (
        gate_b.get("status") != "R3_PROTOCOL194_8RANK_GLOBAL_BATCH4_GLOO_REHEARSAL_PASS"
        or gate_b.get("execution", {}).get("backend") != "gloo"
        or gate_b.get("execution", {}).get("world_size") != 8
        or gate_b.get("execution", {}).get("cuda_initialized") is not False
        or gate_b.get("maximum_gradient_error") != 0.0
        or gate_b.get("maximum_update_error") != 0.0
        or gate_b.get("counters", {}).get("target_model_loads") != 0
        or gate_b.get("counters", {}).get("target_model_forwards") != 0
        or gate_b.get("counters", {}).get("generation_requests") != 0
        or gate_b.get("counters", {}).get("target_optimizer_updates") != 0
        or gate_c.get("status") != "R3_PROTOCOL194_QWEN3_META_WRAP_TREE_AUDIT_PASS"
        or gate_c.get("model_config_sha256") != "f7c4eadfbbf522470667b797a3c89be2524832d2d599797248dc304fff447c30"
        or gate_c.get("checkpoint_weights_read") is not False
        or gate_c.get("cuda_initialized") is not False
        or gate_c.get("selected_wrap_class_counts") != {"Qwen3Attention": 36, "Qwen3MLP": 36}
        or gate_c.get("counters", {}).get("optimizer_updates") != 0
        or gate_c.get("counters", {}).get("weight_loads") != 0
        or test_evidence.get("source_bindings") != observed_sources
        or test_evidence.get("runtime_identity") != trainer.runtime_identity()
    ):
        raise RuntimeError("Protocol194 Gates B-D evidence does not bind/meet the exact-source contract")
    manifest_path = DATA_DIR / "training_manifest.json"
    jsonl_path = DATA_DIR / "selected19_sft.jsonl"
    endpoint_manifest = REPO_ROOT / "docs/evidence/r3_text_reconstructed_20261002/manifests/paired_n20_endpoint_manifest.json"
    for path in (manifest_path, jsonl_path, trainer.MODEL_INVENTORY, endpoint_manifest):
        if path.is_symlink() or not path.is_file():
            raise RuntimeError(f"Protocol194 frozen input missing or unsafe: {path}")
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
        raise RuntimeError(f"Protocol194 frozen input hashes changed: {observed_input_hashes}")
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
            observed_input_hashes, base, protocol193, trainer.runtime_identity()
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
        "protocol194_authorization_absent": True,
        "protocol194_execution_binding_absent": True,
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
            "R3_PROTOCOL194_STAGE": "gate-e-load-only",
            "R3_PROTOCOL194_JOB_ID": JOB_GATE_E,
            "R3_PROTOCOL194_CLAIM_PATH": str(GATE_E_ROOT / f"{JOB_GATE_E}.claim.json"),
            "R3_PROTOCOL194_SOURCE_QUALIFICATION_SHA256": source_qualification_sha256,
            "R3_PROTOCOL194_GATE_E_ROOT": str(GATE_E_ROOT),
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
    require_absent(GATE_E_ROOT, GATE_E_FINAL_ATTESTATION, AUTHORIZATION, EXECUTION_BINDING, RUN_ROOT, ENDPOINT_ROOT)
    trainer, _, supervisor = import_runtime_modules()
    if {"torch", "ray", "transformers", "vllm"}.intersection(sys.modules):
        raise RuntimeError("Protocol194 Gate E parent imported a model/runtime module")
    qualification = verify_source_qualification(trainer)
    prior = verify_protocol193_closed_evidence()
    source_qualification_sha = sha_file(SOURCE_QUALIFICATION)
    model_files = verify_model_inventory_on_disk(trainer)
    inventory_json = read_json(trainer.MODEL_INVENTORY)
    storage = trainer.storage_estimate(inventory_json)
    fresh = trainer.live_host_audit()
    require_expected_host_audit(fresh)
    tmux_version = subprocess.run(
        ["tmux", "-V"], capture_output=True, text=True, timeout=10, check=False
    )
    if tmux_version.returncode != 0 or supervisor.session_exists("r3_sft_protocol194_gate_e_load_only"):
        raise RuntimeError("Protocol194 Gate E tmux transport preflight failed before the one-shot claim")
    if (
        fresh.get("disk_projected_free_bytes", -1) < DISK_GUARD
        or qualification.get("execution_source_sha256") != trainer.execution_source_hashes()
        or len(model_files) != 12
    ):
        raise RuntimeError("Protocol194 Gate E preflight inputs/host do not satisfy the frozen contract")

    GATE_E_ROOT.mkdir(parents=True, exist_ok=False)
    claim_path = GATE_E_ROOT / f"{JOB_GATE_E}.claim.json"
    dispatch_path = GATE_E_ROOT / f"{JOB_GATE_E}.dispatch.json"
    log_path = GATE_E_ROOT / f"{JOB_GATE_E}.stdout_stderr.log"
    session_name = JOB_GATE_E
    argv = gate_e_child_argv()
    environment = gate_e_environment(source_qualification_sha)
    claim = {
        "status": GATE_E_CLAIM_STATUS,
        "protocol": "Protocol194",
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
        "allowed_model_actions": ["load_exact_qwen3_8b_weights_on_eight_ranks", "construct_exact_fsdp_wrap_tree"],
        "forbidden_model_actions": ["tokenizer", "dataset_iteration", "forward", "generation", "optimizer", "endpoint", "critic", "teacher"],
        "retry_permitted": False,
        "resume_permitted": False,
        "created_utc": utc_now(),
    }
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
        "status": "R3_PROTOCOL194_GATE_E_LOAD_ONLY_DISPATCHED",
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


def validate_gate_e_rank_records(
    records: list[dict[str, Any]],
    expected_source_bindings: dict[str, str],
    expected_model_files_sha256: str,
) -> dict[str, Any]:
    if len(records) != 8:
        raise RuntimeError(f"Protocol194 Gate E requires exactly eight rank attestations, observed {len(records)}")
    by_rank = {record.get("rank"): record for record in records}
    if set(by_rank) != set(range(8)):
        raise RuntimeError(f"Protocol194 Gate E rank set mismatch: {sorted(by_rank)}")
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
            record.get("status") != "R3_PROTOCOL194_GATE_E_RANK_LOAD_AND_WRAP_PASS"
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
            raise RuntimeError(f"Protocol194 Gate E rank {rank} failed its load-only/memory contract")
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
    if os.environ.get("R3_PROTOCOL194_STAGE") != "gate-e-load-only":
        raise RuntimeError("Protocol194 load-only child is outside the exact Gate E stage")
    if os.environ.get("R3_PROTOCOL194_JOB_ID") != JOB_GATE_E:
        raise RuntimeError("Protocol194 load-only child has the wrong one-shot job id")
    if os.environ.get("R3_PROTOCOL194_CLAIM_PATH") != str(claim_path):
        raise RuntimeError("Protocol194 load-only child claim path mismatch")
    if os.environ.get("R3_PROTOCOL194_GATE_E_ROOT") != str(GATE_E_ROOT):
        raise RuntimeError("Protocol194 load-only evidence root mismatch")
    if claim_path.is_symlink() or not claim_path.is_file() or submission_path.is_symlink() or not submission_path.is_file():
        raise RuntimeError("Protocol194 load-only child claim/submission evidence is missing or unsafe")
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
        raise RuntimeError("Protocol194 Gate E claim is not the exact load-only command")
    for key, value in gate_e_environment(source_qualification_sha).items():
        if claim.get("environment", {}).get(key) != value:
            raise RuntimeError(f"Protocol194 Gate E environment mismatch: {key}")
    if claim.get("model_inventory_sha256") != EXPECTED_MODEL_INVENTORY:
        raise RuntimeError("Protocol194 Gate E model inventory binding mismatch")
    attestation = read_json(attestation_path)
    if (
        attestation.get("status") != GATE_E_CLAIM_ATTESTATION_STATUS
        or attestation.get("claim_sha256") != sha_file(claim_path)
        or attestation.get("retry_permitted") is not False
    ):
        raise RuntimeError("Protocol194 Gate E dispatch attestation mismatch")
    return claim


def gate_e_load_only_child() -> None:
    claim = require_gate_e_child_claim()
    import torch
    import torch.distributed as dist
    from torch.distributed.fsdp import FullyShardedDataParallel as FSDP
    from transformers import AutoModelForCausalLM
    import r3_train_sft_protocol194 as trainer
    from terminal_rlsd.r3_model_loading import (
        install_compiled_qwen3_rmsnorm,
        load_and_wrap_qwen3_for_protocol194,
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
        raise RuntimeError("Protocol194 Gate E child source/model binding changed before model load")
    failure_path = GATE_E_ROOT / "rank_attestations" / f"rank{rank}.failure.json"
    attestation_path = GATE_E_ROOT / "rank_attestations" / f"rank{rank}.json"
    initialized = False
    original_norm_forward = None
    try:
        if world_size != 8 or not 0 <= rank < 8 or local_rank != rank:
            raise RuntimeError(f"Protocol194 Gate E requires rank=local_rank in 0..7: {(rank, local_rank, world_size)}")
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
            raise RuntimeError(f"Protocol194 Gate E exact model-file revalidation failed: {model_file_check}")
        norm_cls, original_norm_forward, compiled_norm_forward, norm_source_sha = (
            install_compiled_qwen3_rmsnorm(torch)
        )
        fsdp_model, wrap_inventory = load_and_wrap_qwen3_for_protocol194(
            AutoModelForCausalLM,
            trainer.MODEL_DIR,
            torch_module=torch,
            device_id=torch.cuda.current_device(),
        )
        if norm_cls.forward is not compiled_norm_forward:
            raise RuntimeError("Protocol194 Gate E compiled RMSNorm binding changed during model load")
        fsdp_modules = [module for module in fsdp_model.modules() if isinstance(module, FSDP)]
        if len(fsdp_modules) != 73:
            raise RuntimeError(f"Protocol194 Gate E expected root+72 nested FSDP units, observed {len(fsdp_modules)}")
        torch.cuda.synchronize(local_rank)
        dist.barrier()
        free_bytes, total_bytes = torch.cuda.mem_get_info(local_rank)
        device_props = torch.cuda.get_device_properties(local_rank)
        record = {
            "status": "R3_PROTOCOL194_GATE_E_RANK_LOAD_AND_WRAP_PASS",
            "protocol": "Protocol194",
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
            raise RuntimeError("Protocol194 Gate E unexpectedly created a training/endpoint root")
        write_new_json(attestation_path, record)
        dist.barrier()
        del fsdp_model
    except BaseException as exc:
        if not failure_path.exists() and not failure_path.is_symlink():
            write_new_json(
                failure_path,
                {
                    "status": "R3_PROTOCOL194_GATE_E_RANK_LOAD_OR_WRAP_FAILED",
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
    claim_path = GATE_E_ROOT / f"{JOB_GATE_E}.claim.json"
    dispatch_path = GATE_E_ROOT / f"{JOB_GATE_E}.dispatch.json"
    claim_attestation_path = GATE_E_ROOT / f"{JOB_GATE_E}.claim_attestation.json"
    submission_path = GATE_E_ROOT / f"{JOB_GATE_E}.tmux_submission_attempted.json"
    process_path = GATE_E_ROOT / f"{JOB_GATE_E}.child_process_started.json"
    exit_path = GATE_E_ROOT / f"{JOB_GATE_E}.child_exit.json"
    log_path = GATE_E_ROOT / f"{JOB_GATE_E}.stdout_stderr.log"
    required = (claim_path, dispatch_path, claim_attestation_path, submission_path, process_path, exit_path, log_path)
    if any(path.is_symlink() or not path.is_file() for path in required):
        raise RuntimeError("Protocol194 Gate E one-shot lifecycle evidence is incomplete")

    claim = read_json(claim_path)
    dispatch_record = read_json(dispatch_path)
    claim_attestation = read_json(claim_attestation_path)
    submission = read_json(submission_path)
    child_exit = read_json(exit_path)
    claim_sha = sha_file(claim_path)
    job_status = supervisor.inspect_claim(claim_path)
    if (
        claim.get("status") != "R3_PROTOCOL194_GATE_E_LOAD_ONLY_CLAIMED"
        or claim.get("protocol") != "Protocol194"
        or claim.get("job_id") != JOB_GATE_E
        or claim.get("retry_permitted") is not False
        or claim.get("resume_permitted") is not False
        or dispatch_record.get("status") != "R3_JOB_TMUX_SUBMITTED"
        or dispatch_record.get("claim_sha256") != claim_sha
        or claim_attestation.get("status") != "R3_PROTOCOL194_GATE_E_LOAD_ONLY_DISPATCH_CLAIMED"
        or claim_attestation.get("claim_sha256") != claim_sha
        or submission.get("status") != "R3_JOB_TMUX_SUBMISSION_ATTEMPTED"
        or submission.get("claim_sha256") != claim_sha
        or child_exit.get("status") != "R3_JOB_CHILD_EXITED"
        or child_exit.get("claim_sha256") != claim_sha
        or child_exit.get("return_code") != 0
        or job_status.get("status") != "EXITED_OK"
    ):
        raise RuntimeError(f"Protocol194 Gate E one-shot child did not exit successfully: {job_status}")

    rank_dir = GATE_E_ROOT / "rank_attestations"
    if rank_dir.is_symlink() or not rank_dir.is_dir():
        raise RuntimeError("Protocol194 Gate E rank attestation directory is missing or unsafe")
    rank_files = sorted(rank_dir.glob("rank[0-7].json"))
    failure_files = sorted(rank_dir.glob("rank*.failure.json"))
    if len(rank_files) != 8 or failure_files:
        raise RuntimeError("Protocol194 Gate E requires eight successful rank records and no failure records")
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
        raise RuntimeError("Protocol194 Gate E records do not bind the exact qualified source")
    post_model_files = verify_model_inventory_on_disk(trainer)
    post_host = trainer.live_host_audit()
    require_expected_host_audit(post_host)
    protocol193 = verify_protocol193_closed_evidence()
    if (
        protocol193 != claim.get("preserved_protocol193_evidence_sha256")
        or post_host.get("disk_projected_free_bytes", -1) < DISK_GUARD
        or RUN_ROOT.exists()
        or ENDPOINT_ROOT.exists()
        or AUTHORIZATION.exists()
        or EXECUTION_BINDING.exists()
    ):
        raise RuntimeError("Protocol194 Gate E post-load audit detected changed evidence, outputs, or resource guard")
    record = {
        "status": "R3_PROTOCOL194_GATE_E_LOAD_ONLY_FSDP_MEMORY_PASS",
        "protocol": "Protocol194",
        "created_utc": utc_now(),
        "source_commit": qualification["source_commit"],
        "source_qualification_sha256": source_qualification_sha,
        "source_bindings": trainer.execution_source_hashes(),
        "gate_e_claim_sha256": claim_sha,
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
        "protocol194_training_authorization_absent": True,
        "protocol194_execution_binding_absent": True,
        "protocol193_immutable_evidence_sha256": protocol193,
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
        "training": (JOB_TRAIN, "r3_sft_protocol194_training_seed17", "R3_PROTOCOL194_TRAINING_DISPATCH_CLAIMED"),
        "endpoint": (JOB_ENDPOINT, "r3_sft_protocol194_endpoint_seed17", "R3_PROTOCOL194_ENDPOINT_DISPATCH_CLAIMED"),
    }
    if stage not in jobs:
        raise ValueError(stage)
    job_id, session_name, attestation_status = jobs[stage]
    claim_path = STATUS_ROOT / f"{job_id}.claim.json"
    if (
        os.environ.get("R3_PROTOCOL194_STAGE") != stage
        or os.environ.get("R3_PROTOCOL194_JOB_ID") != job_id
        or os.environ.get("R3_PROTOCOL194_CLAIM_PATH") != str(claim_path)
        or os.environ.get("R3_PROTOCOL194_AUTHORIZATION_SHA256") != sha_file(AUTHORIZATION)
        or os.environ.get("R3_PROTOCOL194_EXECUTION_BINDING_SHA256") != sha_file(EXECUTION_BINDING)
    ):
        raise RuntimeError(f"Protocol194 {stage} requires the exact one-shot dispatched child environment")
    for path in (claim_path, STATUS_ROOT / f"{job_id}.claim_attestation.json", STATUS_ROOT / f"{job_id}.tmux_submission_attempted.json"):
        if path.is_symlink() or not path.is_file():
            raise RuntimeError(f"Protocol194 {stage} child claim evidence is missing or unsafe: {path}")
    claim = read_json(claim_path)
    if (
        claim.get("status") != "R3_JOB_DISPATCH_CLAIMED"
        or claim.get("protocol") != "Protocol194"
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
        raise RuntimeError(f"Protocol194 {stage} claim is not the exact frozen dispatch")
    expected_argv = (
        [
            PYTHON, "-m", "torch.distributed.run", "--standalone", "--nnodes=1",
            "--nproc_per_node=8", "--max_restarts=0", str(Path(__file__).resolve()), "training-child",
        ]
        if stage == "training"
        else [PYTHON, str(Path(__file__).resolve()), "endpoint-child"]
    )
    if claim.get("argv") != expected_argv:
        raise RuntimeError(f"Protocol194 {stage} child argv differs from the frozen one-shot command")
    for key in (
        "R3_PROTOCOL194_STAGE",
        "R3_PROTOCOL194_JOB_ID",
        "R3_PROTOCOL194_CLAIM_PATH",
        "R3_PROTOCOL194_AUTHORIZATION_SHA256",
        "R3_PROTOCOL194_EXECUTION_BINDING_SHA256",
    ):
        if claim.get("environment", {}).get(key) != os.environ.get(key):
            raise RuntimeError(f"Protocol194 {stage} child env does not match its durable claim")
    if (
        claim.get("environment", {}).get("CUDA_VISIBLE_DEVICES") != "0,1,2,3,4,5,6,7"
        or claim.get("environment", {}).get("PYTORCH_CUDA_ALLOC_CONF") != "expandable_segments:True"
        or claim.get("environment", {}).get("PYTHONPATH")
        != os.pathsep.join((str(REPO_ROOT / "scripts"), str(R3_ROOT / "source"), str(REPO_ROOT / "src")))
    ):
        raise RuntimeError(f"Protocol194 {stage} child runtime environment differs from the frozen profile")
    attestation = read_json(STATUS_ROOT / f"{job_id}.claim_attestation.json")
    if (
        attestation.get("status") != attestation_status
        or attestation.get("claim_sha256") != sha_file(claim_path)
        or attestation.get("retry_permitted") is not False
        or attestation.get("resume_permitted") is not False
    ):
        raise RuntimeError(f"Protocol194 {stage} claim attestation mismatch")
    require_expected_host_audit(claim.get("fresh_host_audit", {}))
    require_expected_host_audit(attestation.get("fresh_host_audit", {}))
    if attestation.get("fresh_host_audit") != claim.get("fresh_host_audit"):
        raise RuntimeError(f"Protocol194 {stage} claim audit differs between claim and attestation")
    submission = read_json(STATUS_ROOT / f"{job_id}.tmux_submission_attempted.json")
    if (
        submission.get("status") != "R3_JOB_TMUX_SUBMISSION_ATTEMPTED"
        or submission.get("job_id") != job_id
        or submission.get("claim_sha256") != sha_file(claim_path)
        or submission.get("retry_permitted") is not False
    ):
        raise RuntimeError(f"Protocol194 {stage} tmux submission marker mismatch")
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
        if not (STATUS_ROOT / "protocol194_training_preflight_attestation.json").is_file():
            raise RuntimeError("Protocol194 pre-model training preflight is absent")
        require_absent(STATUS_ROOT / "protocol194_training_launch_audit.json")
        launch_audit()
        require_absent(RUN_ROOT, ENDPOINT_ROOT)
        fresh = trainer.live_host_audit()
        require_expected_host_audit(fresh)
        job_id = JOB_TRAIN
        session_name = "r3_sft_protocol194_training_seed17"
        argv = [
            PYTHON, "-m", "torch.distributed.run", "--standalone", "--nnodes=1",
            "--nproc_per_node=8", "--max_restarts=0", str(Path(__file__).resolve()), "training-child",
        ]
        dispatch_status = "R3_PROTOCOL194_TRAINING_DISPATCH_CLAIMED"
    else:
        verify_training_completion(trainer)
        endpoint_preflight = read_json(STATUS_ROOT / "sft_endpoint_preflight.json")
        endpoint_attestation = read_json(STATUS_ROOT / "protocol194_endpoint_preflight_attestation.json")
        if endpoint_preflight.get("status") != "R3_PAIRED_ENDPOINT_MODEL_FREE_PREFLIGHT_PASS":
            raise RuntimeError("Protocol194 frozen SFT endpoint preflight is absent")
        if endpoint_preflight.get("paired_manifest_sha256") != EXPECTED_ENDPOINT_MANIFEST:
            raise RuntimeError("Protocol194 endpoint preflight is bound to another manifest")
        if (
            endpoint_attestation.get("status") != "R3_PROTOCOL194_ENDPOINT_MODEL_FREE_PREFLIGHT_PASS"
            or endpoint_attestation.get("endpoint_preflight_sha256") != sha_file(STATUS_ROOT / "sft_endpoint_preflight.json")
            or endpoint_attestation.get("paired_endpoint_manifest_sha256") != EXPECTED_ENDPOINT_MANIFEST
            or endpoint_attestation.get("training_seal", {}).get("status") != "R3_PROTOCOL194_SFT_15_UPDATES_VALIDATED"
        ):
            raise RuntimeError("Protocol194 endpoint-specific preflight attestation is missing or changed")
        fresh = endpoint.live_host_audit(ENDPOINT_ROOT)
        require_expected_host_audit(fresh)
        job_id = JOB_ENDPOINT
        session_name = "r3_sft_protocol194_endpoint_seed17"
        argv = [PYTHON, str(Path(__file__).resolve()), "endpoint-child"]
        dispatch_status = "R3_PROTOCOL194_ENDPOINT_DISPATCH_CLAIMED"
    claim_path = STATUS_ROOT / f"{job_id}.claim.json"
    result_path = STATUS_ROOT / f"{job_id}.dispatch.json"
    log_path = STATUS_ROOT / f"{job_id}.stdout_stderr.log"
    submission_path = STATUS_ROOT / f"{job_id}.tmux_submission_attempted.json"
    require_absent(claim_path, result_path, log_path, submission_path)
    environment = safe_job_environment()
    environment.update(
        {
            "R3_PROTOCOL194_STAGE": stage,
            "R3_PROTOCOL194_JOB_ID": job_id,
            "R3_PROTOCOL194_CLAIM_PATH": str(claim_path),
            "R3_PROTOCOL194_AUTHORIZATION_SHA256": sha_file(AUTHORIZATION),
            "R3_PROTOCOL194_EXECUTION_BINDING_SHA256": sha_file(EXECUTION_BINDING),
        }
    )
    payload = {
        "status": "R3_JOB_DISPATCH_CLAIMED",
        "protocol": "Protocol194",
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
    return {"status": "R3_PROTOCOL194_JOB_SUBMITTED", "stage": stage, "claim_sha256": sha_file(claim_path), "dispatch": record}


def verify_successful_job(stage: str) -> dict[str, str]:
    jobs = {
        "training": (JOB_TRAIN, "R3_PROTOCOL194_TRAINING_DISPATCH_CLAIMED"),
        "endpoint": (JOB_ENDPOINT, "R3_PROTOCOL194_ENDPOINT_DISPATCH_CLAIMED"),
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
            raise RuntimeError(f"Protocol194 {stage} one-shot completion evidence missing or unsafe: {path}")
    claim = read_json(claim_path)
    dispatch_record = read_json(dispatch_path)
    attestation = read_json(attestation_path)
    submission = read_json(submission_path)
    child_exit = read_json(child_exit_path)
    claim_sha = sha_file(claim_path)
    if (
        claim.get("status") != "R3_JOB_DISPATCH_CLAIMED"
        or claim.get("protocol") != "Protocol194"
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
        raise RuntimeError(f"Protocol194 {stage} job did not complete through its exact successful one-shot claim")
    _, _, supervisor = import_runtime_modules()
    inspected = supervisor.inspect_claim(claim_path)
    if inspected.get("status") != "EXITED_OK":
        raise RuntimeError(f"Protocol194 {stage} supervisor inspection is not EXITED_OK")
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
            evidence = {"status": "R3_PROTOCOL194_MODEL_LOAD_REJECTED", "rank": rank,
                        "layers": layers, "norms": norms, "failures": failures,
                        "optimizer_updates": 0, "generation_requests": 0}
            write_new_json(rank_attestation_dir / f"rank{rank}.failure.json", evidence)
            raise RuntimeError(json.dumps(evidence, sort_keys=True))
        write_new_json(
            rank_attestation_dir / f"rank{rank}.json",
            {
                "status": "R3_PROTOCOL194_MODEL_LOAD_PASS",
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
            raise RuntimeError(f"Protocol194 training evidence missing or unsafe: {path}")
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
        raise RuntimeError("Protocol194 training requires exactly eight successful fresh model-load attestations")
    rank_attestations = [read_json(path) for path in rank_paths]
    if any(
        row.get("status") != "R3_PROTOCOL194_MODEL_LOAD_PASS"
        or row.get("rank") != rank
        or row.get("world_size") != 8
        or row.get("model_config_sha256") != "f7c4eadfbbf522470667b797a3c89be2524832d2d599797248dc304fff447c30"
        or row.get("optimizer_updates") != 0
        or row.get("generation_requests") != 0
        for rank, row in enumerate(rank_attestations)
    ):
        raise RuntimeError("Protocol194 rank-local model-load attestations do not match the eight-rank contract")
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
        or any(row.get("protocol194_added_zero_loss_ranks") != 4 for row in updates)
        or any(row.get("event") != "optimizer_update_complete" for row in updates)
        or any(row.get("optimizer_updates") != row.get("update") for row in updates)
        or any(not math.isfinite(float(row.get("mean_action_token_loss", float("nan")))) for row in updates)
        or complete != {**export, "status": "R3_SFT_15_UPDATES_COMPLETE"}
        or export.get("training_manifest_sha256") != EXPECTED_TRAIN_MANIFEST
        or export.get("training_jsonl_sha256") != EXPECTED_TRAIN_JSONL
        or export.get("base_model_inventory_sha256") != EXPECTED_MODEL_INVENTORY
        or export.get("base_model_config_sha256") != "f7c4eadfbbf522470667b797a3c89be2524832d2d599797248dc304fff447c30"
        or export.get("protocol194_execution_manifest_sha256") != sha_file(DATA_DIR / "execution_manifest_protocol194.json")
        or export.get("model_calls") != 0
        or export.get("generation_requests") != 0
        or export.get("critic_calls") != 0
        or export.get("teacher_forwards") != 0
    ):
        raise RuntimeError("Protocol194 training does not satisfy the exact 15-update/U15 completion contract")
    return {
        "status": "R3_PROTOCOL194_SFT_15_UPDATES_VALIDATED",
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
        raise FileExistsError("Protocol194 endpoint root already exists; no retry/resume")
    _, manifest, _, _, report, report_path = endpoint.build_preflight("SFT", perform_adapter_probe=False)
    if (
        manifest.get("evaluation", {}).get("trajectory_count") != 40
        or sha_file(endpoint.PAIRED_MANIFEST) != EXPECTED_ENDPOINT_MANIFEST
        or report.get("target_trajectories") != 40
        or report.get("optimizer_updates") != 0
        or report.get("critic_calls") != 0
        or report.get("teacher_forwards") != 0
    ):
        raise RuntimeError("Protocol194 SFT endpoint model-free preflight failed")
    require_expected_host_audit(report["fresh_host_audit"])
    write_new_json(report_path, report)
    record = {
        "status": "R3_PROTOCOL194_ENDPOINT_MODEL_FREE_PREFLIGHT_PASS",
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
    write_new_json(STATUS_ROOT / "protocol194_endpoint_preflight_attestation.json", record)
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
        raise RuntimeError("Protocol194 paired endpoint requires exactly 40 canonical rows in both conditions")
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
        raise RuntimeError("Protocol194 SFT endpoint contains duplicate paired identities")
    result = {
        "status": "R3_PROTOCOL194_SELECTED19_SFT_ENDPOINT_COMPLETE",
        "protocol": "Protocol194",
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
    write_new_json(STATUS_ROOT / "protocol194_result_pack.json", result)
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
            "gate-d-tests",
            "seal-source-qualification",
            "gate-e-preflight",
            GATE_E_CHILD_MODE,
            "gate-e-status",
            "gate-e-validate",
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
    args = parser.parse_args(argv)
    if args.mode == "gate-d-tests":
        result = run_gate_d_exact_source_tests()
    elif args.mode == "seal-source-qualification":
        result = seal_source_qualification()
    elif args.mode == "gate-e-preflight":
        result = gate_e_preflight_and_dispatch()
    elif args.mode == GATE_E_CHILD_MODE:
        gate_e_load_only_child()
        return
    elif args.mode == "gate-e-status":
        result = gate_e_status()
    elif args.mode == "gate-e-validate":
        result = validate_gate_e_completion()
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
