#!/usr/bin/env python3
"""One bounded, action-only Qwen3-8B R3 full-parameter SFT run."""

from __future__ import annotations

import argparse
import hashlib
import json
import math
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
import time
from datetime import datetime, timezone

from r3_protocol197_environment import validate_torchrun_environment
from r3_protocol198_binding import (
    P198_SOURCE_QUALIFICATION,
    p198_recovery_binding,
    require_exact_recovery_binding,
)

from terminal_rlsd.r3_sft import (
    causal_next_token_targets,
    deterministic_epoch_batches,
    global_token_loss_scale,
    rank_training_arrays,
)
from terminal_rlsd.r3_distributed_batch import expand_global_batch_for_world_size
from terminal_rlsd.r3_model_loading import load_and_wrap_qwen3_for_protocol196
from r3_sft_selective_logits import selective_action_token_loss
from r3_sft_run_root import claim_shared_run_root


MODEL_DIR = Path("/mnt/data/ywj/seta_reproduction_20260826/models/Qwen3-8B")
DATA_DIR = Path("/mnt/data/ywj/experiments/r3_text_reconstructed_n20_20261002/data")
RUN_DIR = Path("/mnt/data/ywj/experiments/r3_text_reconstructed_n20_20261002/runs/sft_protocol197_selected19_seed17_3epoch")
PROJECT_ROOT = Path(__file__).resolve().parents[1]
BASE_COMMIT = "35cd6df836a0ded088a5f9dc01c8762868f8e60a"
MODEL_INVENTORY = PROJECT_ROOT / "docs/evidence/r3_text_reconstructed_20261002/manifests/qwen3_8b_model_inventory.json"
MANIFEST = DATA_DIR / "training_manifest.json"
LEGACY_PROTOCOL187_EXECUTION_MANIFEST = DATA_DIR / "execution_manifest_protocol187.json"
PROTOCOL197_EXECUTION_MANIFEST = DATA_DIR / "execution_manifest_protocol197.json"
PROTOCOL197_AUTHORIZATION = PROJECT_ROOT / "docs/evidence/r3_text_reconstructed_20261002/status/protocol197_20261007/R3_PROTOCOL197_MODEL_CALL_AUTHORIZED.json"
PROTOCOL197_SOURCE_QUALIFICATION = PROJECT_ROOT / "docs/evidence/r3_text_reconstructed_20261002/status/protocol197_20261007/qualification/source_qualification_v3.json"
PROTOCOL197_GATE_E_ATTESTATION = PROJECT_ROOT / "docs/evidence/r3_text_reconstructed_20261002/status/protocol197_20261007/qualification/gate_e_model_load_only_attestation.json"
PROTOCOL197_GATE_E_REVERSE_VERIFICATION = PROJECT_ROOT / "docs/evidence/r3_text_reconstructed_20261002/status/protocol198_20261007/qualification/requalification_v6/gate_e_closeout_github_reverse_verification.json"
PROTOCOL198_GATE_D_PREFLIGHT = PROJECT_ROOT / "docs/evidence/r3_text_reconstructed_20261002/status/protocol198_20261007/qualification/requalification_v6/gate_d_live_premodel_preflight.json"
PROTOCOL198_GATE_D_PREFLIGHT_LOG = PROJECT_ROOT / "docs/evidence/r3_text_reconstructed_20261002/status/protocol198_20261007/qualification/requalification_v6/gate_d_live_premodel_preflight_output.json"
PROTOCOL197_EXECUTION_BINDING_FIELDS = frozenset({
    "status", "protocol", "base_commit", "r3_execution_commit",
    "legacy_protocol187_execution_manifest_sha256", "original_training_manifest_sha256",
    "training_jsonl_sha256", "model_inventory_sha256", "model_config_sha256",
    "endpoint_manifest_sha256", "base_endpoint_evidence_sha256", "source_qualification_sha256",
    "gate_e_attestation_sha256", "gate_e_github_reverse_verification_sha256",
    "runtime_identity", "training_run_root", "endpoint_run_root", "status_root", "model_path",
    "training_config", "execution_source_sha256", "authorization_sha256", "gate_e_rank_summary",
    "source_commit", "gate_d_preflight_sha256", "recovery198",
})
PROTOCOL197_AUTHORIZATION_FIELDS = frozenset({
    "status", "protocol", "scope", "base_commit", "source_qualification_sha256",
    "gate_e_attestation_sha256", "gate_e_github_reverse_verification_sha256", "training_config",
    "training_manifest_sha256", "training_jsonl_sha256", "model_inventory_sha256",
    "model_config_sha256", "endpoint_manifest_sha256", "legacy_protocol187_execution_manifest_sha256",
    "base_endpoint_evidence_sha256", "runtime_identity", "source_bindings", "training_run_root",
    "endpoint_run_root", "status_root", "one_shot", "forbidden", "gate_e_rank_summary",
    "gate_d_preflight_sha256", "recovery198",
})
JSONL = DATA_DIR / "selected19_sft.jsonl"
PREFLIGHT = Path("/mnt/data/ywj/experiments/r3_text_reconstructed_n20_20261002/status_protocol197_20261007/training_preflight.json")
ENDPOINT_MANIFEST = PROJECT_ROOT / "docs/evidence/r3_text_reconstructed_20261002/manifests/paired_n20_endpoint_manifest.json"
BASE_ENDPOINT_SUMMARY = Path("/mnt/data/ywj/experiments/r3_text_reconstructed_n20_20261002/runs/endpoint_base_seed17_eval40/summary.json")
BASE_ENDPOINT_SEAL = BASE_ENDPOINT_SUMMARY.parent / "R3_ENDPOINT_SEAL.json"
BASE_ENDPOINT_TRAJECTORIES = BASE_ENDPOINT_SUMMARY.parent / "trajectories.jsonl"
BASE_ENDPOINT_ASSISTANT_OUTPUTS = BASE_ENDPOINT_SUMMARY.parent / "assistant_outputs.jsonl"
SFT_ENDPOINT_RUN = Path("/mnt/data/ywj/experiments/r3_text_reconstructed_n20_20261002/runs/endpoint_sft_protocol197_u15_seed17_eval40")
DISK_GUARD_BYTES = 1_100_000_000_000
DISK_RESERVE_BYTES = 50_000_000_000
ANCILLARY_OUTPUT_BOUND_BYTES = 1_000_000_000
EXPECTED_RUNTIME_EXECUTABLE = "/mnt/data/ywj/rlsd_terminal_runtime08/venv/bin/python"
EXPECTED_RUNTIME_PREFIX = "/mnt/data/ywj/rlsd_terminal_runtime08/venv"
EXPECTED_RUNTIME_PYTHON = "3.12.14"
EXPECTED_RUNTIME_PACKAGES = {
    "hydra-core": "1.3.2",
    "omegaconf": "2.3.0",
    "pyarrow": "20.0.0",
    "ray": "2.44.0",
    "torch": "2.7.0+cu128",
    "transformers": "4.53.0",
    "vllm": "0.9.2",
    "safetensors": "0.5.3",
    "tokenizers": "0.21.2",
    "skyrl-train": "0.1.0",
    "skyrl-gym": "0.1.1",
}
EXPECTED_BASE_ENDPOINT_EVIDENCE_SHA256 = {
    "summary": "e82c11cab3d32e950a4b6b04842764c0c221120c3b483b81dd5b5b865cddefb3",
    "seal": "28032839a7fa23d411fa4922cf6513248e0a0b4bdbb69c2efe2a4506a3042c1d",
    "trajectories": "e81bab8576f086e6e4923d3c86c70a7c2248e03beb621a0daa05fde30c7cb619",
    "assistant_outputs": "a86a6b996ff593ba99322cc671aa986fd1a6f4021c532793b0555c58bdaeb50c",
}
EXPECTED_PROTOCOL187_EXECUTION_MANIFEST_SHA256 = "bccc4dc55b1be0d7c7722334025ecfa93c332b1b2df0602025f38ad8e1933dae"
EXPECTED_MODEL_CONFIG_SHA256 = "f7c4eadfbbf522470667b797a3c89be2524832d2d599797248dc304fff447c30"
PROTOCOL197_TRAINING_JOB_ID = "r3_sft_protocol197_training_seed17"
EXPECTED_GPU_COUNT = 8
EXPECTED_WORLD_SIZE = 8
MAX_IDLE_GPU_UTILIZATION = 5
RELATED_PROCESS_RE = re.compile(
    r"(?i)(task03_grpo|task04_lr|task04_|r3_train_sft_protocol197\.py\s+--run|r3_eval_endpoint_protocol197|"
    r"r3_sft_attempt05_executor\.py\s+train-run|"
    r"r3_sft_job_supervisor_protocol197\.py\s+run-claimed-job)"
)
SEED = 17
EPOCHS = 3
GLOBAL_BATCH = 4
LEARNING_RATE = 1e-6
MAX_GRAD_NORM = 1.0
TRAINING_CONFIG = {
    "seed": SEED,
    "epochs": EPOCHS,
    "global_batch_examples": GLOBAL_BATCH,
    "gradient_accumulation_steps": 1,
    "optimizer": "AdamW",
    "learning_rate": LEARNING_RATE,
    "learning_rate_schedule": "constant",
    "betas": [0.9, 0.999],
    "epsilon": 1e-8,
    "weight_decay": 0.0,
    "max_grad_norm": MAX_GRAD_NORM,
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
}


def sha_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(4 * 1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def scan_related_processes(proc_root: Path = Path("/proc"), own_pid: int | None = None) -> list[dict[str, Any]]:
    """Read process cmdlines and return only known R3/TASK03/TASK04 workers."""

    own_pid = os.getpid() if own_pid is None else own_pid
    related: list[dict[str, Any]] = []
    for entry in Path(proc_root).iterdir():
        if not entry.name.isdigit():
            continue
        pid = int(entry.name)
        if pid == own_pid:
            continue
        try:
            command = (entry / "cmdline").read_bytes().replace(b"\0", b" ").decode(
                "utf-8", errors="replace"
            ).strip()
        except (FileNotFoundError, PermissionError, ProcessLookupError):
            continue
        if RELATED_PROCESS_RE.search(command):
            related.append({"pid": pid, "command": command[:1200]})
    return related


def parse_idle_gpu_inventory(stdout: str) -> list[dict[str, int]]:
    rows: list[dict[str, int]] = []
    for line in stdout.splitlines():
        columns = [part.strip() for part in line.split(",")]
        if len(columns) != 3:
            raise RuntimeError(f"unparseable nvidia-smi row: {line!r}")
        rows.append(
            {"index": int(columns[0]), "memory_used_mib": int(columns[1]), "utilization_percent": int(columns[2])}
        )
    if len(rows) != EXPECTED_GPU_COUNT or sorted(row["index"] for row in rows) != list(range(EXPECTED_GPU_COUNT)):
        raise RuntimeError(f"expected exactly eight indexed GPUs, found {rows}")
    if any(
        row["memory_used_mib"] != 0 or row["utilization_percent"] > MAX_IDLE_GPU_UTILIZATION
        for row in rows
    ):
        raise RuntimeError(f"GPU idle gate failed: {rows}")
    return rows


def projected_disk_free_bytes(free_bytes: int) -> int:
    projected = int(free_bytes) - DISK_RESERVE_BYTES
    if projected < DISK_GUARD_BYTES:
        raise RuntimeError(
            f"disk guard fails: free={free_bytes}, reserve={DISK_RESERVE_BYTES}, projected={projected}"
        )
    return projected


def require_regular_file(path: Path, label: str) -> None:
    if path.is_symlink() or not path.is_file():
        raise RuntimeError(f"{label} must be a regular non-symlink file: {path}")


def canonical_sha(value: object) -> str:
    raw = json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=False).encode()
    return hashlib.sha256(raw).hexdigest()


def execution_source_hashes() -> dict[str, str]:
    """Return the canonical source map shared by executor and trainer gates."""
    return {
        "materializer": sha_file(PROJECT_ROOT / "scripts/r3_materialize_sft_data.py"),
        "selective_logits": sha_file(PROJECT_ROOT / "scripts/r3_sft_selective_logits.py"),
        "run_root_claim": sha_file(PROJECT_ROOT / "scripts/r3_sft_run_root.py"),
        "trainer": sha_file(Path(__file__).resolve()),
        "serializer": sha_file(PROJECT_ROOT / "src/terminal_rlsd/r3_sft.py"),
        "distributed_batch": sha_file(PROJECT_ROOT / "src/terminal_rlsd/r3_distributed_batch.py"),
        "fsdp_wrap_policy": sha_file(PROJECT_ROOT / "src/terminal_rlsd/r3_fsdp_wrap.py"),
        "model_loading": sha_file(PROJECT_ROOT / "src/terminal_rlsd/r3_model_loading.py"),
        "provenance_validator": sha_file(PROJECT_ROOT / "src/terminal_rlsd/provenance.py"),
        "endpoint_wrapper": sha_file(PROJECT_ROOT / "scripts/r3_eval_endpoint_protocol197.py"),
        "job_supervisor": sha_file(PROJECT_ROOT / "scripts/r3_sft_job_supervisor_protocol197.py"),
        "protocol197_document": sha_file(
            PROJECT_ROOT / "docs/197_R3_ENVIRONMENT_CONTRACT_RECOVERY.md"
        ),
        "protocol197_executor": sha_file(PROJECT_ROOT / "scripts/r3_protocol197_executor.py"),
        "rehearsal": sha_file(PROJECT_ROOT / "scripts/r3_protocol197_batch_padding_rehearsal.py"),
        "meta_wrap_audit": sha_file(PROJECT_ROOT / "scripts/r3_protocol197_qwen3_meta_wrap_audit.py"),
        "structure_validator": sha_file(PROJECT_ROOT / "scripts/r3_qwen3_structure_candidate.py"),
        "distributed_batch_tests": sha_file(PROJECT_ROOT / "tests/test_r3_protocol197_distributed_batch.py"),
        "fsdp_wrap_tests": sha_file(PROJECT_ROOT / "tests/test_r3_protocol197_fsdp_wrap.py"),
        "model_loading_tests": sha_file(PROJECT_ROOT / "tests/test_r3_protocol197_model_loading.py"),
        "scientific_parity_tests": sha_file(PROJECT_ROOT / "tests/test_r3_protocol197_scientific_parity.py"),
        "gate_e_tests": sha_file(PROJECT_ROOT / "tests/test_r3_protocol197_gate_e.py"),
        "torchrun_environment_helper": sha_file(PROJECT_ROOT / "scripts/r3_protocol197_environment.py"),
        "torchrun_environment_probe": sha_file(
            PROJECT_ROOT / "tests/probes/r3_protocol197_torchrun_environment_probe.py"
        ),
    }


def protocol198_source_paths() -> dict[str, str]:
    """Return the expanded role-to-path map bound by Protocol198 only."""
    return {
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
        "protocol198_binding_helper": "scripts/r3_protocol198_binding.py",
        "protocol198_gates_script": "scripts/r3_protocol198_gates.py",
        "protocol198_document": "docs/198_R3_GATE_E_EVIDENCE_CLOSEOUT_AND_CONDITIONAL_CONTINUATION.md",
        "protocol198_requalification_iteration2_document": "docs/199_PROTOCOL198_PRECLAIM_REQUALIFICATION_ITERATION_2.md",
        "protocol198_requalification_iteration3_document": "docs/200_PROTOCOL198_GATE_D_ZERO_ACTIVITY_FIX_AND_ITERATION_3.md",
        "protocol198_requalification_iteration4_document": "docs/201_PROTOCOL198_GATE_D_SHARED_ZERO_ACTIVITY_VALIDATOR_FIX_ITERATION_4.md",
        "protocol198_requalification_iteration5_document": "docs/202_PROTOCOL198_GATE_D_SOURCE_BINDING_ATTESTATION_FIX_ITERATION_5.md",
        "protocol198_requalification_iteration6_document": "docs/203_PROTOCOL198_AUTHORIZATION_SOURCE_MAP_CONTRACT_FIX_ITERATION_6.md",
        "protocol198_binding_tests": "tests/test_r3_protocol198_binding.py",
        "torchrun_environment_helper": "scripts/r3_protocol197_environment.py",
        "torchrun_environment_probe": "tests/probes/r3_protocol197_torchrun_environment_probe.py",
    }


def protocol198_source_hashes() -> dict[str, str]:
    return {
        role: sha_file(PROJECT_ROOT / relative_path)
        for role, relative_path in protocol198_source_paths().items()
    }


def validate_protocol198_recovery_binding(expected: dict, observed: object) -> dict:
    """Consumer-side exact schema check shared by preflight and trainer loading."""
    require_exact_recovery_binding(expected, observed)
    return dict(expected)


def frozen_base_execution_source_hashes(manifest: dict) -> dict[str, str]:
    """Recheck the original training manifest against its frozen Git blobs.

    Protocol187 overlays are separately bound below; the historical R3 data
    manifest remains byte-for-byte unchanged and its original source contract
    is verified from the base commit, not confused with the overlay trainer.
    """
    commit = str(manifest.get("r3_execution_commit", ""))
    expected_paths = {
        "materializer": "scripts/r3_materialize_sft_data.py",
        "provenance_validator": "src/terminal_rlsd/provenance.py",
        "serializer": "src/terminal_rlsd/r3_sft.py",
        "trainer": "scripts/r3_train_sft.py",
    }
    hashes: dict[str, str] = {}
    for name, relative_path in expected_paths.items():
        result = subprocess.run(
            ["git", "show", f"{commit}:{relative_path}"],
            cwd=PROJECT_ROOT,
            check=True,
            capture_output=True,
        )
        hashes[name] = hashlib.sha256(result.stdout).hexdigest()
    return hashes


def require_frozen_base_execution_commit(manifest: dict[str, Any], *, label: str) -> None:
    """Keep historical data/evaluator identity distinct from Protocol197 source HEAD."""

    if manifest.get("r3_execution_commit") != BASE_COMMIT:
        raise RuntimeError(f"{label} differs from the frozen base execution commit")


def load_protocol197_execution_binding(manifest: dict) -> dict:
    if (
        LEGACY_PROTOCOL187_EXECUTION_MANIFEST.is_symlink()
        or not LEGACY_PROTOCOL187_EXECUTION_MANIFEST.is_file()
        or sha_file(LEGACY_PROTOCOL187_EXECUTION_MANIFEST) != EXPECTED_PROTOCOL187_EXECUTION_MANIFEST_SHA256
    ):
        raise RuntimeError("immutable Protocol187 execution binding is missing, unsafe, or changed")
    if PROTOCOL197_EXECUTION_MANIFEST.is_symlink() or not PROTOCOL197_EXECUTION_MANIFEST.is_file():
        raise RuntimeError("Protocol197 execution binding is missing or unsafe")
    binding = json.loads(PROTOCOL197_EXECUTION_MANIFEST.read_text(encoding="utf-8"))
    if set(binding) != PROTOCOL197_EXECUTION_BINDING_FIELDS:
        raise RuntimeError("Protocol197 execution binding field set is not exact")
    require_regular_file(PROTOCOL197_SOURCE_QUALIFICATION, "Protocol197 source qualification")
    require_regular_file(PROTOCOL197_GATE_E_ATTESTATION, "Protocol197 Gate E attestation")
    require_regular_file(PROTOCOL197_GATE_E_REVERSE_VERIFICATION, "Protocol197 Gate E GitHub reverse verification")
    source_qualification = json.loads(PROTOCOL197_SOURCE_QUALIFICATION.read_text(encoding="utf-8"))
    gate_e = json.loads(PROTOCOL197_GATE_E_ATTESTATION.read_text(encoding="utf-8"))
    recovery198 = p198_recovery_binding(PROJECT_ROOT)
    p198_qualification = json.loads(P198_SOURCE_QUALIFICATION.read_text(encoding="utf-8"))
    require_regular_file(PROTOCOL198_GATE_D_PREFLIGHT, "Protocol198 Gate D pre-model preflight")
    require_regular_file(PROTOCOL198_GATE_D_PREFLIGHT_LOG, "Protocol198 Gate D preflight log")
    gate_d_preflight = json.loads(PROTOCOL198_GATE_D_PREFLIGHT.read_text(encoding="utf-8"))
    if (
        binding.get("status") != "R3_PROTOCOL197_EXECUTION_BINDING_FROZEN"
        or binding.get("protocol") != "Protocol197"
        or binding.get("legacy_protocol187_execution_manifest_sha256") != EXPECTED_PROTOCOL187_EXECUTION_MANIFEST_SHA256
        or binding.get("training_run_root") != str(RUN_DIR)
        or binding.get("endpoint_run_root") != str(SFT_ENDPOINT_RUN)
        or binding.get("model_path") != str(MODEL_DIR)
        or binding.get("status_root") != str(PREFLIGHT.parent)
        or binding.get("original_training_manifest_sha256") != sha_file(MANIFEST)
        or binding.get("training_jsonl_sha256") != sha_file(JSONL)
        or binding.get("model_inventory_sha256") != sha_file(MODEL_INVENTORY)
        or binding.get("model_config_sha256") != EXPECTED_MODEL_CONFIG_SHA256
        or binding.get("endpoint_manifest_sha256") != sha_file(ENDPOINT_MANIFEST)
        or binding.get("base_endpoint_evidence_sha256") != EXPECTED_BASE_ENDPOINT_EVIDENCE_SHA256
        or binding.get("source_qualification_sha256") != sha_file(PROTOCOL197_SOURCE_QUALIFICATION)
        or binding.get("gate_e_attestation_sha256") != sha_file(PROTOCOL197_GATE_E_ATTESTATION)
        or binding.get("gate_e_github_reverse_verification_sha256") != sha_file(PROTOCOL197_GATE_E_REVERSE_VERIFICATION)
        or binding.get("gate_e_rank_summary") != gate_e.get("rank_summary")
        or binding.get("source_commit") != source_qualification.get("source_commit")
        or binding.get("r3_execution_commit") != manifest.get("r3_execution_commit")
        or binding.get("training_config") != TRAINING_CONFIG
        or binding.get("runtime_identity") != runtime_identity()
        or binding.get("execution_source_sha256") != execution_source_hashes()
        or binding.get("recovery198") is None
        or gate_d_preflight.get("status") != "R3_PROTOCOL198_GATE_D_LIVE_PREMODEL_PREFLIGHT_PASS"
        or gate_d_preflight.get("protocol") != "Protocol198"
        or gate_d_preflight.get("phase") != "gate-d"
        or gate_d_preflight.get("pre_model_helper_source_sha256") != sha_file(PROJECT_ROOT / "scripts/r3_protocol197_executor.py")
        or gate_d_preflight.get("source_bindings") != protocol198_source_hashes()
        or gate_d_preflight.get("preflight_log_sha256") != sha_file(PROTOCOL198_GATE_D_PREFLIGHT_LOG)
        or gate_d_preflight.get("claim_created") is not False
        or gate_d_preflight.get("run_root_created") is not False
        or any(gate_d_preflight.get(key) != 0 for key in (
            "model_weight_loads", "model_forwards", "generation_requests",
            "optimizer_constructions", "optimizer_updates", "critic_calls",
            "teacher_forwards", "endpoint_trajectories",
        ))
        or binding.get("gate_d_preflight_sha256") != sha_file(PROTOCOL198_GATE_D_PREFLIGHT)
        or p198_qualification.get("execution_source_sha256") != protocol198_source_hashes()
        or p198_qualification.get("protocol") != "Protocol198"
        or p198_qualification.get("source_paths") != protocol198_source_paths()
    ):
        raise RuntimeError("Protocol197 execution binding differs from exact frozen inputs/runtime sources")
    validate_protocol198_recovery_binding(recovery198, binding.get("recovery198"))
    if PROTOCOL197_AUTHORIZATION.is_symlink() or not PROTOCOL197_AUTHORIZATION.is_file():
        raise RuntimeError("Protocol197 training authorization is missing or unsafe")
    if sha_file(PROTOCOL197_AUTHORIZATION) != binding.get("authorization_sha256"):
        raise RuntimeError("Protocol197 authorization bytes are not bound by the execution manifest")
    authorization = json.loads(PROTOCOL197_AUTHORIZATION.read_text(encoding="utf-8"))
    expected_authorization = {
        "status": "R3_PROTOCOL197_MODEL_CALL_AUTHORIZED",
        "protocol": "Protocol197",
        "scope": "one_fresh_selected19_sft_and_one_frozen_40_key_endpoint",
        "base_commit": manifest.get("r3_execution_commit"),
        "source_qualification_sha256": sha_file(PROTOCOL197_SOURCE_QUALIFICATION),
        "gate_e_attestation_sha256": sha_file(PROTOCOL197_GATE_E_ATTESTATION),
        "gate_e_github_reverse_verification_sha256": sha_file(PROTOCOL197_GATE_E_REVERSE_VERIFICATION),
        "training_config": TRAINING_CONFIG,
        "training_manifest_sha256": sha_file(MANIFEST),
        "training_jsonl_sha256": sha_file(JSONL),
        "model_inventory_sha256": sha_file(MODEL_INVENTORY),
        "model_config_sha256": EXPECTED_MODEL_CONFIG_SHA256,
        "endpoint_manifest_sha256": sha_file(ENDPOINT_MANIFEST),
        "legacy_protocol187_execution_manifest_sha256": EXPECTED_PROTOCOL187_EXECUTION_MANIFEST_SHA256,
        "base_endpoint_evidence_sha256": EXPECTED_BASE_ENDPOINT_EVIDENCE_SHA256,
        "runtime_identity": runtime_identity(),
        "source_bindings": binding.get("execution_source_sha256"),
        "training_run_root": str(RUN_DIR),
        "endpoint_run_root": str(SFT_ENDPOINT_RUN),
        "status_root": str(PREFLIGHT.parent),
        "one_shot": {"training_dispatches": 1, "endpoint_dispatches": 1, "resume": False, "retry": False},
        "forbidden": ["TASK04", "R4", "extra_seed", "blind", "Terminal-Bench", "credit_experiments", "cleanup"],
        "gate_e_rank_summary": gate_e.get("rank_summary"),
        "gate_d_preflight_sha256": sha_file(PROTOCOL198_GATE_D_PREFLIGHT),
        "recovery198": recovery198,
    }
    if (
        set(authorization) != PROTOCOL197_AUTHORIZATION_FIELDS
        or set(expected_authorization) != PROTOCOL197_AUTHORIZATION_FIELDS
        or authorization != expected_authorization
    ):
        raise RuntimeError("Protocol197 authorization does not exactly cover the frozen one-run scope")
    validate_protocol198_recovery_binding(recovery198, authorization.get("recovery198"))
    return binding


def require_protocol197_training_dispatch() -> dict:
    """Reject direct trainer --run unless the unique Protocol197 claim was submitted."""
    if (
        os.environ.get("R3_PROTOCOL197_STAGE") != "training"
        or os.environ.get("R3_PROTOCOL197_JOB_ID") != PROTOCOL197_TRAINING_JOB_ID
        or os.environ.get("R3_PROTOCOL197_CLAIM_PATH") != str(PREFLIGHT.parent / f"{PROTOCOL197_TRAINING_JOB_ID}.claim.json")
        or os.environ.get("R3_PROTOCOL197_AUTHORIZATION_SHA256") != sha_file(PROTOCOL197_AUTHORIZATION)
    ):
        raise RuntimeError("Protocol197 training requires its exact one-shot dispatched child environment")
    claim_path = Path(os.environ["R3_PROTOCOL197_CLAIM_PATH"])
    if claim_path.parent != PREFLIGHT.parent:
        raise RuntimeError("Protocol197 claim is outside the frozen status root")
    if claim_path.is_symlink() or not claim_path.is_file():
        raise RuntimeError("Protocol197 one-shot training claim is missing or unsafe")
    claim = json.loads(claim_path.read_text(encoding="utf-8"))
    expected_claim_fields = {
        "status": "R3_JOB_DISPATCH_CLAIMED",
        "protocol": "Protocol197",
        "stage": "training",
        "job_id": PROTOCOL197_TRAINING_JOB_ID,
        "session_name": "r3_sft_protocol197_training_seed17",
        "cwd": str(PROJECT_ROOT),
        "authorization_sha256": os.environ["R3_PROTOCOL197_AUTHORIZATION_SHA256"],
        "execution_binding_sha256": sha_file(PROTOCOL197_EXECUTION_MANIFEST),
        "supervisor_sha256": sha_file(PROJECT_ROOT / "scripts/r3_sft_job_supervisor_protocol197.py"),
        "retry_permitted": False,
        "resume_permitted": False,
    }
    if any(claim.get(key) != value for key, value in expected_claim_fields.items()):
        raise RuntimeError("Protocol197 training dispatch claim is not the exact authorized claim")
    expected_argv = [
        EXPECTED_RUNTIME_EXECUTABLE,
        "-m",
        "torch.distributed.run",
        "--standalone",
        "--nnodes=1",
        "--nproc_per_node=8",
        "--max_restarts=0",
        str(PROJECT_ROOT / "scripts/r3_protocol197_executor.py"),
        "training-child",
    ]
    if claim.get("argv") != expected_argv or claim.get("environment_sha256") != canonical_sha(claim.get("environment")):
        raise RuntimeError("Protocol197 claim command or environment binding is not exact")
    environment = claim.get("environment", {})
    validate_torchrun_environment(environment, os.environ, world_size=8)
    for key in (
        "R3_PROTOCOL197_STAGE",
        "R3_PROTOCOL197_JOB_ID",
        "R3_PROTOCOL197_CLAIM_PATH",
        "R3_PROTOCOL197_AUTHORIZATION_SHA256",
        "R3_PROTOCOL197_EXECUTION_BINDING_SHA256",
    ):
        if environment.get(key) != os.environ.get(key):
            raise RuntimeError("Protocol197 child environment does not match its one-shot claim")
    expected_pythonpath = os.pathsep.join(
        (str(PROJECT_ROOT / "scripts"), str(DATA_DIR.parent / "source"), str(PROJECT_ROOT / "src"))
    )
    for key, expected in (
        ("CUDA_VISIBLE_DEVICES", "0,1,2,3,4,5,6,7"),
        ("PYTORCH_CUDA_ALLOC_CONF", "expandable_segments:True"),
        ("PYTHONPATH", expected_pythonpath),
        ("OMP_NUM_THREADS", "1"),
    ):
        if environment.get(key) != expected or os.environ.get(key) != expected:
            raise RuntimeError(f"Protocol197 training child runtime profile mismatch: {key}")
    claim_attestation_path = claim_path.parent / f"{PROTOCOL197_TRAINING_JOB_ID}.claim_attestation.json"
    if claim_attestation_path.is_symlink() or not claim_attestation_path.is_file():
        raise RuntimeError("Protocol197 claim attestation is missing or unsafe")
    claim_attestation = json.loads(claim_attestation_path.read_text(encoding="utf-8"))
    if (
        claim_attestation.get("status") != "R3_PROTOCOL197_TRAINING_DISPATCH_CLAIMED"
        or claim_attestation.get("claim_sha256") != sha_file(claim_path)
        or claim_attestation.get("authorization_sha256") != os.environ["R3_PROTOCOL197_AUTHORIZATION_SHA256"]
        or claim_attestation.get("fresh_host_audit") != claim.get("fresh_host_audit")
        or claim_attestation.get("retry_permitted") is not False
        or claim_attestation.get("resume_permitted") is not False
    ):
        raise RuntimeError("Protocol197 claim attestation does not bind the exact one-shot claim")
    submission_path = claim_path.parent / f"{PROTOCOL197_TRAINING_JOB_ID}.tmux_submission_attempted.json"
    if submission_path.is_symlink() or not submission_path.is_file():
        raise RuntimeError("Protocol197 durable tmux submission marker is missing or unsafe")
    submission = json.loads(submission_path.read_text(encoding="utf-8"))
    if (
        submission.get("status") != "R3_JOB_TMUX_SUBMISSION_ATTEMPTED"
        or submission.get("job_id") != PROTOCOL197_TRAINING_JOB_ID
        or submission.get("claim_sha256") != sha_file(claim_path)
        or submission.get("retry_permitted") is not False
        or submission.get("resume_permitted") is not False
    ):
        raise RuntimeError("Protocol197 tmux submission marker does not bind the exact one-shot claim")
    return {
        "claim_sha256": sha_file(claim_path),
        "claim_attestation_sha256": sha_file(claim_attestation_path),
        "submission_sha256": sha_file(submission_path),
    }


def storage_estimate(inventory: dict) -> dict:
    files = inventory.get("files")
    if not isinstance(files, list) or not files:
        raise RuntimeError("cannot estimate R3 output storage from an empty model inventory")
    source_weight_bytes = sum(
        int(item["bytes"]) for item in files if str(item["path"]).endswith(".safetensors")
    )
    source_other_bytes = sum(
        int(item["bytes"]) for item in files if not str(item["path"]).endswith(".safetensors")
    )
    if source_weight_bytes <= 0 or source_other_bytes <= 0:
        raise RuntimeError("R3 model inventory lacks weights or required non-weight assets")
    # Source weights are BF16; the frozen trainer loads FP32 parameters and exports
    # them once at U15.  No intermediate optimizer/model checkpoint is written.
    final_export_upper_bound = 2 * source_weight_bytes + source_other_bytes
    checkpoint_upper_bound = 0
    required_peak_reservation = (
        final_export_upper_bound + checkpoint_upper_bound + ANCILLARY_OUTPUT_BOUND_BYTES
    )
    estimate = {
        "source_model_inventory_bytes": sum(int(item["bytes"]) for item in files),
        "source_weight_bytes": source_weight_bytes,
        "source_non_weight_bytes": source_other_bytes,
        "final_fp32_export_upper_bound_bytes": final_export_upper_bound,
        "intermediate_checkpoint_upper_bound_bytes": checkpoint_upper_bound,
        "training_data_logs_and_endpoint_artifact_upper_bound_bytes": ANCILLARY_OUTPUT_BOUND_BYTES,
        "required_peak_reservation_bytes": required_peak_reservation,
        "configured_disk_reserve_bytes": DISK_RESERVE_BYTES,
    }
    if required_peak_reservation > DISK_RESERVE_BYTES:
        raise RuntimeError(f"R3 conservative output estimate exceeds disk reserve: {estimate}")
    return estimate


def runtime_identity() -> dict:
    from importlib.metadata import PackageNotFoundError, version

    packages = {}
    for name in EXPECTED_RUNTIME_PACKAGES:
        try:
            packages[name] = version(name)
        except PackageNotFoundError:
            packages[name] = None

    observed = {
        "python_executable": os.path.abspath(sys.executable),
        "python_prefix": os.path.abspath(sys.prefix),
        "python_version": ".".join(map(str, sys.version_info[:3])),
        "packages": packages,
    }
    expected = {
        "python_executable": EXPECTED_RUNTIME_EXECUTABLE,
        "python_prefix": EXPECTED_RUNTIME_PREFIX,
        "python_version": EXPECTED_RUNTIME_PYTHON,
        "packages": EXPECTED_RUNTIME_PACKAGES,
    }
    if observed != expected:
        raise RuntimeError(f"R3 pinned runtime identity mismatch: {observed}")
    return observed


def write_new_json(path: Path, value: dict) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o644)
    with os.fdopen(fd, "w", encoding="utf-8") as handle:
        json.dump(value, handle, sort_keys=True, indent=2, ensure_ascii=False)
        handle.write("\n")
        handle.flush()
        os.fsync(handle.fileno())
    dir_fd = os.open(path.parent, os.O_RDONLY)
    try:
        os.fsync(dir_fd)
    finally:
        os.close(dir_fd)


def live_host_audit() -> dict:
    """Read-only host checks used by both preflight and the immediate launcher gate."""
    related_processes = scan_related_processes()
    if related_processes:
        raise RuntimeError(f"related TASK03/TASK04/R3 process already exists: {related_processes}")

    result = subprocess.run(
        [
            "nvidia-smi",
            "--query-gpu=index,memory.used,utilization.gpu",
            "--format=csv,noheader,nounits",
        ],
        check=True,
        capture_output=True,
        text=True,
        timeout=15,
    )
    gpu_rows = parse_idle_gpu_inventory(result.stdout)

    disk = shutil.disk_usage("/mnt/data")
    projected = projected_disk_free_bytes(disk.free)
    return {
        "host": __import__("socket").gethostname(),
        "related_processes": related_processes,
        "gpus": gpu_rows,
        "gpu_idle": True,
        "disk_total_bytes": disk.total,
        "disk_used_bytes": disk.used,
        "disk_free_bytes": disk.free,
        "disk_reserve_bytes": DISK_RESERVE_BYTES,
        "disk_projected_free_bytes": projected,
        "disk_guard_bytes": DISK_GUARD_BYTES,
        "output_root_absent": not RUN_DIR.exists(),
    }


def verify_base_endpoint_evidence() -> dict[str, str]:
    paths = {
        "summary": BASE_ENDPOINT_SUMMARY,
        "seal": BASE_ENDPOINT_SEAL,
        "trajectories": BASE_ENDPOINT_TRAJECTORIES,
        "assistant_outputs": BASE_ENDPOINT_ASSISTANT_OUTPUTS,
    }
    for name, path in paths.items():
        require_regular_file(path, f"frozen paired BASE endpoint {name}")
    observed = {name: sha_file(path) for name, path in paths.items()}
    if observed != EXPECTED_BASE_ENDPOINT_EVIDENCE_SHA256:
        raise RuntimeError("R3 paired BASE endpoint evidence differs from its frozen 22/40 result")
    return observed


def load_data() -> tuple[dict, list[dict]]:
    for path, label in (
        (MANIFEST, "frozen training manifest"),
        (JSONL, "frozen training JSONL"),
        (MODEL_INVENTORY, "frozen model inventory"),
        (MODEL_DIR / "config.json", "frozen Qwen3-8B config"),
        (ENDPOINT_MANIFEST, "frozen endpoint manifest"),
        (LEGACY_PROTOCOL187_EXECUTION_MANIFEST, "immutable Protocol187 execution binding"),
        (PROTOCOL197_EXECUTION_MANIFEST, "Protocol197 execution binding"),
    ):
        require_regular_file(path, label)
    manifest_bytes = MANIFEST.read_bytes()
    manifest = json.loads(manifest_bytes)
    if manifest.get("status") != "R3_SELECTED19_TRAINING_DATA_FROZEN":
        raise RuntimeError("R3 training data manifest is not frozen")
    if manifest.get("training_config") != TRAINING_CONFIG:
        raise RuntimeError("R3 frozen training configuration differs from the executable contract")
    require_frozen_base_execution_commit(manifest, label="R3 training manifest")
    if manifest.get("execution_source_sha256") != frozen_base_execution_source_hashes(manifest):
        raise RuntimeError("original R3 source bindings differ from their frozen Git blobs")
    load_protocol197_execution_binding(manifest)
    if manifest.get("runtime_identity") != runtime_identity():
        raise RuntimeError("R3 materialization runtime differs from this pinned executable")
    if sha_file(JSONL) != manifest.get("training_jsonl_sha256"):
        raise RuntimeError("materialized R3 training JSONL hash mismatch")
    if sha_file(MODEL_INVENTORY) != manifest.get("model_inventory_sha256"):
        raise RuntimeError("frozen Qwen3-8B inventory hash mismatch")
    inventory = json.loads(MODEL_INVENTORY.read_text(encoding="utf-8"))
    if inventory.get("status") != "QWEN3_8B_MODEL_FILES_FROZEN_FROM_TASK03_PREMODEL_MANIFEST":
        raise RuntimeError("Qwen3-8B model inventory is not frozen")
    observed_files = []
    for item in inventory.get("files", []):
        relative = Path(item["path"])
        if relative.is_absolute() or ".." in relative.parts:
            raise RuntimeError("unsafe path in frozen model inventory")
        path = MODEL_DIR / relative
        if path.is_symlink() or not path.is_file():
            raise RuntimeError(f"frozen Qwen3-8B asset missing or symlinked: {relative}")
        row = {"path": relative.as_posix(), "bytes": path.stat().st_size, "sha256": sha_file(path)}
        if row != item:
            raise RuntimeError(f"frozen Qwen3-8B asset identity mismatch: {relative}")
        observed_files.append(row)
    if not observed_files or len(observed_files) != len(inventory.get("files", [])):
        raise RuntimeError("frozen Qwen3-8B inventory is empty or incomplete")
    if sha_file(MODEL_DIR / "config.json") != manifest.get("model_config_sha256"):
        raise RuntimeError("frozen Qwen3-8B config hash mismatch")
    if json.loads((MODEL_DIR / "config.json").read_text(encoding="utf-8")).get("torch_dtype") != "bfloat16":
        raise RuntimeError("R3 storage estimate requires the frozen BF16 Qwen3-8B source dtype")
    if manifest.get("storage_estimate") != storage_estimate(inventory):
        raise RuntimeError("R3 frozen storage estimate differs from the exact model inventory")
    rows = [json.loads(line) for line in JSONL.read_text(encoding="utf-8").splitlines() if line]
    if len(rows) != 19:
        raise RuntimeError(f"expected 19 materialized SFT examples, got {len(rows)}")
    if canonical_sha([row["identity"] for row in rows]) != manifest.get("ordered_identity_canonical_sha256"):
        raise RuntimeError("ordered R3 training identity digest mismatch")
    for row in rows:
        if set(row) != {"identity", "input_ids", "attention_mask", "labels", "action_token_count"}:
            raise RuntimeError("materialized SFT row contains unapproved fields")
        if not (len(row["input_ids"]) == len(row["attention_mask"]) == len(row["labels"])):
            raise RuntimeError("materialized SFT arrays have inconsistent lengths")
        if sum(label != -100 for label in row["labels"]) != row["action_token_count"]:
            raise RuntimeError("materialized SFT action-token count differs from labels")
        for token, label in zip(row["input_ids"], row["labels"]):
            if label != -100 and token != label:
                raise RuntimeError("active label differs from its input token")
    return manifest, rows


def preflight() -> None:
    if not MODEL_DIR.is_dir() or MODEL_DIR.is_symlink():
        raise RuntimeError("Qwen3-8B model directory is missing or symlinked")
    if (MODEL_DIR / "model.safetensors.index.json").is_symlink() or not (MODEL_DIR / "model.safetensors.index.json").is_file():
        raise RuntimeError("Qwen3-8B safetensors index is missing")
    manifest, rows = load_data()
    execution_binding = load_protocol197_execution_binding(manifest)
    endpoint_manifest = json.loads(ENDPOINT_MANIFEST.read_text(encoding="utf-8"))
    if endpoint_manifest.get("status") != "FROZEN_BEFORE_FIRST_R3_MODEL_CALL":
        raise RuntimeError("paired R3 endpoint manifest is not frozen")
    if endpoint_manifest.get("evaluation", {}).get("scope") != "R3_TEXT_RECONSTRUCTED_N20_IN_POOL_PAIRED_ENDPOINT":
        raise RuntimeError("paired R3 endpoint manifest scope mismatch")
    base_endpoint_hashes = verify_base_endpoint_evidence()
    if RUN_DIR.exists() or RUN_DIR.is_symlink():
        raise FileExistsError(f"R3 SFT output already exists; refusing resume/overwrite: {RUN_DIR}")
    if SFT_ENDPOINT_RUN.exists() or SFT_ENDPOINT_RUN.is_symlink():
        raise FileExistsError(f"R3 SFT endpoint root already exists; refusing a guaranteed collision: {SFT_ENDPOINT_RUN}")
    if PREFLIGHT.exists():
        raise FileExistsError(f"R3 SFT preflight already exists; refusing overwrite: {PREFLIGHT}")
    host_audit = live_host_audit()
    runtime = runtime_identity()
    payload = {
        "status": "R3_SFT_MODEL_FREE_PRELAUNCH_PASS",
        "created_utc": datetime.now(timezone.utc).isoformat(),
        "host": host_audit["host"],
        "model_path": str(MODEL_DIR),
        "model_config_sha256": manifest["model_config_sha256"],
        "model_inventory_sha256": sha_file(MODEL_INVENTORY),
        "training_jsonl_sha256": sha_file(JSONL),
        "training_manifest_sha256": sha_file(MANIFEST),
        "paired_endpoint_manifest_sha256": sha_file(ENDPOINT_MANIFEST),
        "base_endpoint_evidence_sha256": base_endpoint_hashes,
        "r3_execution_commit": manifest["r3_execution_commit"],
        "execution_source_sha256": execution_source_hashes(),
        "protocol197_execution_manifest_sha256": sha_file(PROTOCOL197_EXECUTION_MANIFEST),
        "protocol197_execution_manifest_canonical_sha256": canonical_sha(execution_binding),
        "examples": len(rows),
        "action_label_tokens": sum(row["action_token_count"] for row in rows),
        "training_config": TRAINING_CONFIG,
        "storage_estimate": storage_estimate(json.loads(MODEL_INVENTORY.read_text(encoding="utf-8"))),
        "target_optimizer_updates": EPOCHS * ((len(rows) + GLOBAL_BATCH - 1) // GLOBAL_BATCH),
        "learning_rate": LEARNING_RATE,
        "disk_free_bytes": host_audit["disk_free_bytes"],
        "disk_reserve_bytes": DISK_RESERVE_BYTES,
        "disk_projected_free_bytes": host_audit["disk_projected_free_bytes"],
        "disk_guard_bytes": DISK_GUARD_BYTES,
        "output_root_absent": True,
        "live_host_audit": host_audit,
        "runtime_identity": runtime,
        "model_loads": 0,
        "model_forward_calls": 0,
        "generation_requests": 0,
        "optimizer_updates": 0,
        "critic_calls": 0,
        "teacher_forwards": 0,
        "endpoint_trajectories": 0,
    }
    write_new_json(PREFLIGHT, payload)
    print(json.dumps(payload, sort_keys=True), flush=True)


def launch_audit_only() -> None:
    """Repeat the resource and immutable-input gate immediately before torchrun."""
    runtime = runtime_identity()
    manifest, rows = load_data()
    execution_binding = load_protocol197_execution_binding(manifest)
    if not PREFLIGHT.is_file():
        raise RuntimeError("durable R3 SFT preflight missing before launch")
    gate = json.loads(PREFLIGHT.read_text(encoding="utf-8"))
    if gate.get("status") != "R3_SFT_MODEL_FREE_PRELAUNCH_PASS":
        raise RuntimeError("durable R3 SFT preflight is not PASS")
    if (
        gate.get("training_jsonl_sha256") != sha_file(JSONL)
        or gate.get("training_manifest_sha256") != sha_file(MANIFEST)
        or gate.get("model_inventory_sha256") != sha_file(MODEL_INVENTORY)
        or gate.get("paired_endpoint_manifest_sha256") != sha_file(ENDPOINT_MANIFEST)
    ):
        raise RuntimeError("R3 SFT inputs changed after model-free preflight")
    audit = live_host_audit()
    record = {
        "status": "R3_SFT_IMMEDIATE_PRELAUNCH_AUDIT_PASS",
        "runtime_identity": runtime,
        "training_manifest_sha256": sha_file(MANIFEST),
        "training_jsonl_sha256": sha_file(JSONL),
        "protocol197_execution_manifest_sha256": sha_file(PROTOCOL197_EXECUTION_MANIFEST),
        "protocol197_execution_manifest_canonical_sha256": canonical_sha(execution_binding),
        "model_inventory_sha256": sha_file(MODEL_INVENTORY),
        "examples": len(rows),
        "target_optimizer_updates": EPOCHS * ((len(rows) + GLOBAL_BATCH - 1) // GLOBAL_BATCH),
        "live_host_audit": audit,
        "model_loads": 0,
        "model_forward_calls": 0,
        "generation_requests": 0,
        "optimizer_updates": 0,
        "critic_calls": 0,
        "teacher_forwards": 0,
        "endpoint_trajectories": 0,
    }
    print(json.dumps(record, sort_keys=True), flush=True)


def train() -> None:
    dispatch_evidence = require_protocol197_training_dispatch()
    runtime = runtime_identity()
    manifest, rows = load_data()
    execution_binding = load_protocol197_execution_binding(manifest)
    if not PREFLIGHT.is_file():
        raise RuntimeError("durable R3 SFT model-free preflight missing")
    gate = json.loads(PREFLIGHT.read_text(encoding="utf-8"))
    if gate.get("status") != "R3_SFT_MODEL_FREE_PRELAUNCH_PASS":
        raise RuntimeError("R3 SFT preflight status is not PASS")
    if (
        gate.get("training_jsonl_sha256") != sha_file(JSONL)
        or gate.get("training_manifest_sha256") != sha_file(MANIFEST)
        or gate.get("model_inventory_sha256") != sha_file(MODEL_INVENTORY)
        or gate.get("paired_endpoint_manifest_sha256") != sha_file(ENDPOINT_MANIFEST)
    ):
        raise RuntimeError("training data changed after R3 SFT preflight")
    observed_base_evidence = verify_base_endpoint_evidence()
    base_summary = json.loads(BASE_ENDPOINT_SUMMARY.read_text(encoding="utf-8"))
    base_seal = json.loads(BASE_ENDPOINT_SEAL.read_text(encoding="utf-8"))
    if (
        base_summary.get("scope") != "R3_TEXT_RECONSTRUCTED_N20_IN_POOL_PAIRED_ENDPOINT"
        or base_summary.get("status") != "R3_BASE_QWEN3_8B_ZERO_UPDATE_EVAL_COMPLETE"
        or base_summary.get("completed_trajectories") != 40
        or base_summary.get("target_trajectories") != 40
        or base_summary.get("evaluation_manifest_sha256") != sha_file(ENDPOINT_MANIFEST)
        or base_summary.get("optimizer_updates") != 0
        or base_summary.get("critic_calls") != 0
        or base_summary.get("teacher_forwards") != 0
        or base_summary.get("runtime_failure_count") != 0
        or not isinstance(base_summary.get("success_count"), int)
        or not 0 <= base_summary.get("success_count", -1) <= 40
        or base_seal.get("status") != "R3_PAIRED_ENDPOINT_40_OF_40_VALIDATED"
        or base_seal.get("condition") != "R3_BASE_QWEN3_8B_ZERO_UPDATE"
        or base_seal.get("paired_manifest_sha256") != sha_file(ENDPOINT_MANIFEST)
        or base_seal.get("summary_sha256") != sha_file(BASE_ENDPOINT_SUMMARY)
        or base_seal.get("trajectories_sha256") != observed_base_evidence["trajectories"]
        or base_seal.get("assistant_outputs_sha256") != observed_base_evidence["assistant_outputs"]
        or base_seal.get("success_count") != base_summary.get("success_count")
        or base_seal.get("model_calls") != base_summary.get("model_calls")
        or base_seal.get("runtime_identity") != runtime
    ):
        raise RuntimeError("R3 paired BASE endpoint completion contract failed")
    if SFT_ENDPOINT_RUN.exists() or SFT_ENDPOINT_RUN.is_symlink():
        raise FileExistsError(f"R3 SFT endpoint root already exists; refusing a guaranteed collision: {SFT_ENDPOINT_RUN}")

    import random
    import torch
    import torch.distributed as dist
    from torch.distributed.fsdp import (
        FullyShardedDataParallel as FSDP,
        StateDictType,
        FullStateDictConfig,
    )
    from transformers import AutoModelForCausalLM, AutoTokenizer

    local_rank = int(os.environ["LOCAL_RANK"])
    world_size = int(os.environ["WORLD_SIZE"])
    if world_size != EXPECTED_WORLD_SIZE:
        raise RuntimeError(
            f"Protocol197 requires 8 ranks for effective global batch 4, got {world_size}"
        )
    torch.cuda.set_device(local_rank)
    dist.init_process_group(backend="nccl")
    rank = dist.get_rank()
    torch.manual_seed(SEED + rank)
    random.seed(SEED + rank)

    def initialize_run_root(run_root: Path) -> None:
        (run_root / "metrics").mkdir()
        (run_root / "exports").mkdir()
        run_started = {
            "status": "R3_SFT_RUN_STARTED",
            "protocol197_training_dispatch_evidence": dispatch_evidence,
            "started_utc": datetime.now(timezone.utc).isoformat(),
            "host": __import__("socket").gethostname(),
            "base_commit": manifest["base_commit"],
            "r3_execution_commit": manifest["r3_execution_commit"],
            "runtime_identity": runtime,
            "training_manifest_sha256": sha_file(MANIFEST),
            "protocol197_execution_manifest_sha256": sha_file(PROTOCOL197_EXECUTION_MANIFEST),
            "protocol197_execution_manifest_canonical_sha256": canonical_sha(execution_binding),
            "training_jsonl_sha256": sha_file(JSONL),
            "model_config_sha256": manifest["model_config_sha256"],
            "model_inventory_sha256": sha_file(MODEL_INVENTORY),
            "base_endpoint_evidence_sha256": observed_base_evidence,
            "world_size": world_size,
            "effective_global_batch": GLOBAL_BATCH,
            "zero_loss_padding_rank_indices": list(range(GLOBAL_BATCH, EXPECTED_WORLD_SIZE)),
            "seed": SEED,
            "training_config": TRAINING_CONFIG,
            "target_optimizer_updates": EPOCHS * ((len(rows) + GLOBAL_BATCH - 1) // GLOBAL_BATCH),
            "generation_requests": 0,
            "critic_calls": 0,
            "teacher_forwards": 0,
            "endpoint_trajectories": 0,
        }
        write_new_json(run_root / "RUN_STARTED.json", run_started)

    claim_shared_run_root(
        RUN_DIR,
        rank=rank,
        distributed=dist,
        initialize_root=initialize_run_root,
    )

    tokenizer = AutoTokenizer.from_pretrained(str(MODEL_DIR), local_files_only=True, trust_remote_code=False)
    fsdp_model, wrap_inventory = load_and_wrap_qwen3_for_protocol196(
        AutoModelForCausalLM,
        MODEL_DIR,
        torch_module=torch,
        device_id=torch.cuda.current_device(),
    )
    if wrap_inventory != {
        "qwen3_decoder_layers": 36,
        "qwen3_attention_units": 36,
        "qwen3_mlp_units": 36,
        "wrap_class_names": ["Qwen3Attention", "Qwen3MLP"],
    }:
        raise RuntimeError(f"Protocol197 wrapped Qwen3 unit inventory mismatch: {wrap_inventory}")
    optimizer = torch.optim.AdamW(
        fsdp_model.parameters(),
        lr=LEARNING_RATE,
        betas=(0.9, 0.999),
        eps=1e-8,
        weight_decay=0.0,
        foreach=False,
    )
    events_path = RUN_DIR / "metrics/update_metrics.jsonl"
    update_index = 0
    started = time.monotonic()
    for epoch in range(EPOCHS):
        batches = deterministic_epoch_batches(
            len(rows), seed=SEED, epoch_index=epoch, global_batch_size=GLOBAL_BATCH
        )
        for batch in batches:
            real_count = sum(index is not None for index in batch)
            expanded_batch = expand_global_batch_for_world_size(
                batch,
                world_size=world_size,
                global_batch_size=GLOBAL_BATCH,
            )
            arrays = rank_training_arrays(rows, expanded_batch, rank)
            input_ids = arrays["input_ids"]
            input_tensor = torch.tensor([input_ids], dtype=torch.long, device=f"cuda:{local_rank}")
            targets = torch.tensor(
                [causal_next_token_targets(arrays["labels"])],
                dtype=torch.long,
                device=f"cuda:{local_rank}",
            )
            attention = torch.tensor(
                [arrays["attention_mask"]], dtype=torch.long, device=f"cuda:{local_rank}"
            )
            token_count = (targets != -100).sum(dtype=torch.long)
            global_tokens = token_count.clone()
            dist.all_reduce(global_tokens, op=dist.ReduceOp.SUM)
            if int(global_tokens.item()) <= 0:
                raise RuntimeError("effective batch contains no active action labels")

            optimizer.zero_grad(set_to_none=True)
            local_loss_sum, output, selective_positions = selective_action_token_loss(
                fsdp_model,
                input_ids=input_tensor,
                attention_mask=attention,
                causal_targets=targets,
            )
            loss_scale = global_token_loss_scale(world_size, int(global_tokens.item()))
            loss = local_loss_sum * loss_scale
            if not torch.isfinite(loss):
                raise RuntimeError("non-finite R3 SFT loss")
            loss.backward()
            raw_grad_norm = FSDP.clip_grad_norm_(fsdp_model.parameters(), MAX_GRAD_NORM)
            if not torch.isfinite(raw_grad_norm):
                raise RuntimeError("non-finite R3 SFT pre-clip gradient norm")
            optimizer.step()
            update_index += 1
            optimizer_state_dtypes = set()
            for state in optimizer.state.values():
                for key in ("exp_avg", "exp_avg_sq"):
                    value = state.get(key)
                    if value is not None:
                        optimizer_state_dtypes.add(str(value.dtype))
            if not optimizer_state_dtypes or optimizer_state_dtypes != {"torch.float32"}:
                raise RuntimeError(
                    f"R3 optimizer moments must be FP32, observed={sorted(optimizer_state_dtypes)}"
                )

            loss_sum_all = local_loss_sum.detach().clone()
            dist.all_reduce(loss_sum_all, op=dist.ReduceOp.SUM)
            if rank == 0:
                record = {
                    "event": "optimizer_update_complete",
                    "update": update_index,
                    "epoch": epoch + 1,
                    "batch_in_epoch": (update_index - 1) % len(batches) + 1,
                    "real_examples": real_count,
                    "distributed_zero_loss_pad_rows": world_size - real_count,
                    "protocol197_added_zero_loss_ranks": world_size - GLOBAL_BATCH,
                    "preexisting_final_batch_padding_slots": GLOBAL_BATCH - real_count,
                    "active_action_tokens": int(global_tokens.item()),
                    "local_selective_logit_positions_rank0": int(selective_positions.numel()),
                    "global_loss_normalization": "sum_all_rank_action_tokens",
                    "local_rank_loss_scale": loss_scale,
                    "mean_action_token_loss": float((loss_sum_all / global_tokens).item()),
                    "raw_gradient_norm_before_clip": float(raw_grad_norm.item()),
                    "clip_threshold": MAX_GRAD_NORM,
                    "clip_applied": float(raw_grad_norm.item()) > MAX_GRAD_NORM,
                    "elapsed_sec": time.monotonic() - started,
                    "optimizer_updates": update_index,
                    "parameter_and_optimizer_state_dtype": "float32",
                    "forward_backward_compute_dtype": "bfloat16",
                    "generation_requests": 0,
                    "critic_calls": 0,
                    "teacher_forwards": 0,
                }
                fd = os.open(events_path, os.O_WRONLY | os.O_CREAT | os.O_APPEND, 0o644)
                with os.fdopen(fd, "a", encoding="utf-8") as handle:
                    handle.write(json.dumps(record, sort_keys=True) + "\n")
                    handle.flush()
                    os.fsync(handle.fileno())
            del output, selective_positions, targets, local_loss_sum, loss, input_tensor, attention
            dist.barrier()

    if update_index != 15:
        raise RuntimeError(f"expected 15 R3 optimizer updates, recorded {update_index}")
    update_rows = [json.loads(line) for line in events_path.read_text(encoding="utf-8").splitlines() if line]
    if len(update_rows) != 15 or [row.get("update") for row in update_rows] != list(range(1, 16)):
        raise RuntimeError("durable R3 update ledger is not exactly 15 ordered optimizer updates")
    if sum(int(row["active_action_tokens"]) for row in update_rows) != 48087:
        raise RuntimeError("observed R3 action-label presentations differ from the frozen 48,087 budget")
    if any(not math.isfinite(float(row["mean_action_token_loss"])) for row in update_rows):
        raise RuntimeError("R3 update ledger contains a non-finite loss")
    dist.barrier()
    with FSDP.state_dict_type(
        fsdp_model,
        StateDictType.FULL_STATE_DICT,
        FullStateDictConfig(offload_to_cpu=True, rank0_only=True),
    ):
        full_state = fsdp_model.state_dict()
    dist.barrier()
    if rank == 0:
        export_dir = RUN_DIR / "exports/final_sft"
        export_dir.mkdir(parents=True, exist_ok=False)
        fsdp_model.module.save_pretrained(
            export_dir,
            state_dict=full_state,
            safe_serialization=True,
            max_shard_size="4GB",
        )
        tokenizer.save_pretrained(export_dir)
        export_files = []
        for path in sorted(p for p in export_dir.rglob("*") if p.is_file()):
            export_files.append(
                {"path": path.relative_to(export_dir).as_posix(), "bytes": path.stat().st_size, "sha256": sha_file(path)}
            )
        export_record = {
            "status": "R3_SFT_FINAL_EXPORT_COMPLETE",
            "export_path": str(export_dir),
            "export_files": export_files,
            "optimizer_updates": update_index,
            "examples": len(rows),
            "action_label_token_presentations": sum(row["action_token_count"] for row in rows) * EPOCHS,
            "base_model_path": str(MODEL_DIR),
            "base_model_config_sha256": manifest["model_config_sha256"],
            "base_model_inventory_sha256": sha_file(MODEL_INVENTORY),
            "training_config": TRAINING_CONFIG,
            "training_manifest_sha256": sha_file(MANIFEST),
            "protocol197_execution_manifest_sha256": sha_file(PROTOCOL197_EXECUTION_MANIFEST),
            "protocol197_execution_manifest_canonical_sha256": canonical_sha(execution_binding),
            "r3_execution_commit": manifest["r3_execution_commit"],
            "runtime_identity": runtime,
            "training_jsonl_sha256": sha_file(JSONL),
            "model_calls": 0,
            "generation_requests": 0,
            "critic_calls": 0,
            "teacher_forwards": 0,
            "endpoint_trajectories": 0,
            "wall_seconds": time.monotonic() - started,
        }
        if not (export_dir / "model.safetensors.index.json").is_file():
            raise RuntimeError("final SFT export lacks safetensors index")
        write_new_json(RUN_DIR / "exports/final_export_manifest.json", export_record)
        write_new_json(RUN_DIR / "RUN_COMPLETE.json", {**export_record, "status": "R3_SFT_15_UPDATES_COMPLETE"})
        print(json.dumps(export_record, sort_keys=True), flush=True)
    dist.barrier()
    dist.destroy_process_group()


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--preflight-only", action="store_true")
    parser.add_argument("--launch-audit-only", action="store_true")
    parser.add_argument("--run", action="store_true")
    args = parser.parse_args()
    if sum((args.preflight_only, args.launch_audit_only, args.run)) != 1:
        parser.error("choose exactly one of --preflight-only, --launch-audit-only, or --run")
    if args.preflight_only:
        preflight()
    elif args.launch_audit_only:
        launch_audit_only()
    else:
        train()


if __name__ == "__main__":
    main()
