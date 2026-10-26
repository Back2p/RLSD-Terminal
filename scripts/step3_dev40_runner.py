#!/usr/bin/env python3
"""One-shot Step3 evaluation on the frozen Task86 DEV40 grid.

The evaluator imports the pinned Task86 harness and N20 inference core. It does
not train, download models, or use any old evaluation claim or run directory.
"""

from __future__ import annotations

import argparse
import builtins
import hashlib
import importlib
import importlib.util
import inspect
import json
import os
import shutil
import subprocess
import sys
import tempfile
import time
import traceback
from pathlib import Path
from typing import Any


HERE = Path(__file__).resolve()
REPO_ROOT = HERE.parents[1]
RUN_IDENTITIES = {
    "task117-v12-step3-dev40-r3-20261026": {
        "run_root": "/mnt/data/ywj/task117_v12_step3_dev40_r3_20261026",
        "branch": "codex/step3-r3-runtime-contract-fix-20261026",
        "authorization_issue_url": "https://github.com/Back2p/RLSD-Terminal/issues/30#issuecomment-6401195373",
        "authorization_issue_comment_id": 6401195373,
        "runtime_qualification_required": False,
    },
    "task117-v12-step3-dev40-r4-20261026": {
        "run_root": "/mnt/data/ywj/task117_v12_step3_dev40_r4_20261026",
        "branch": "codex/step3-autonomous-dev40-r4-20261026",
        "authorization_issue_url": "https://github.com/Back2p/RLSD-Terminal/issues/34#issuecomment-6405141597",
        "authorization_issue_comment_id": 6405141597,
        "runtime_qualification_required": True,
    },
}
Q4_RUNTIME_QUALIFICATION = {
    "run_id": "task117-step3-gpu-runtime-qual-r4-20261026",
    "run_root": "/mnt/data/ywj/task117_step3_gpu_runtime_qual_r4_20261026",
    "execution_commit": "28d9d9913a16f55a850e22e19012bcbb348bcbad",
    "execution_branch": "codex/step3-autonomous-q4-20261026",
    "config_sha256": "d552a2299aff6289a1aa10c52228736ee9522e17b71d0da76e088e32e68f6c1e",
    "claim_sha256": "dbbaae0221f0aed90d20dbb733d69dcd3699cac6d2a575a48719be88296ddd1e",
    "claim_file_sha256": "dbbaae0221f0aed90d20dbb733d69dcd3699cac6d2a575a48719be88296ddd1e",
    "receipt_sha256": "d4000fa7d60fbdf159f4a5cb091db1984da990cee8f4b1bc49431d9547aef5bd",
    "worker_map_sha256": "adeeced6062f2eef05cb389cfc4314602ef32b67f544a29b428cd4616e84c34c",
    "model_weights_sha256": "2f4e6e4bbbbf713623b2d684808e106db6e459401a782c15d8eca0b4950c88a8",
    "export_manifest_sha256": "dbae89a29bd27e4ae97bd2e676be1889abe5a0982e7e761baffeb7a6ace7758e",
}
METADATA_FILES = (
    "added_tokens.json",
    "chat_template.jinja",
    "config.json",
    "generation_config.json",
    "merges.txt",
    "special_tokens_map.json",
    "tokenizer.json",
    "tokenizer_config.json",
    "vocab.json",
)
TOKENIZER_COMPARE_FILES = (
    "added_tokens.json",
    "chat_template.jinja",
    "special_tokens_map.json",
    "tokenizer.json",
    "tokenizer_config.json",
)
GIB = 1024**3
CORE_REQUIRED_EXISTING_ATTRS = (
    "ROOT",
    "MODEL",
    "BASE_MODEL",
    "RUN_DIR",
    "PREFLIGHT_PATH",
    "CONDITION",
    "SUMMARY_STATUS",
    "EVALUATION_SCOPE",
    "PARENT_TRAINING_UPDATES",
    "EXPECTED_MANIFEST_SHA256",
    "EXPECTED_PARQUET_SHA256",
    "EXPECTED_MODEL_CONFIG_SHA256",
    "DISK_GUARD_BYTES",
    "MAX_INPUT_TOKENS",
    "MAX_GENERATE_TOKENS_PER_TURN",
    "MAX_TURNS",
    "MAX_OUTPUT_CHARS",
    "TRAIN_PARQUET",
)
CORE_ALLOWED_DYNAMIC_ATTRS = frozenset({
    "CHECKPOINT_TREE_SHA256",
    "PARENT_TRAINING_EVIDENCE",
    "VLLM_HF_OVERRIDES",
    "MODEL_CALL_CEILING",
    "EVALUATION_RUNTIME_EVIDENCE",
})


class EvalGateError(RuntimeError):
    pass


def _json_bytes(payload: Any) -> bytes:
    return (json.dumps(payload, sort_keys=True, indent=2, ensure_ascii=False) + "\n").encode("utf-8")


def canonical_sha(payload: Any) -> str:
    raw = json.dumps(payload, sort_keys=True, separators=(",", ":"), ensure_ascii=False).encode("utf-8")
    return hashlib.sha256(raw).hexdigest()


def _binding_plan_sha(plan: dict[str, Any]) -> str:
    def json_value(value: Any) -> Any:
        if isinstance(value, Path):
            return str(value)
        if isinstance(value, dict):
            return {str(key): json_value(item) for key, item in value.items()}
        if isinstance(value, (list, tuple)):
            return [json_value(item) for item in value]
        return value

    return canonical_sha(json_value(plan))


def sha256_file(path: Path, *, progress: bool = False) -> str:
    digest = hashlib.sha256()
    total = 0
    next_report = GIB
    started = time.monotonic()
    with path.open("rb") as stream:
        while True:
            block = stream.read(8 * 1024 * 1024)
            if not block:
                break
            digest.update(block)
            total += len(block)
            if progress and total >= next_report:
                elapsed = max(time.monotonic() - started, 1e-6)
                print(json.dumps({
                    "event": "model_hash_progress",
                    "file": str(path),
                    "bytes_read": total,
                    "bytes_total": path.stat().st_size,
                    "mib_per_sec": round(total / elapsed / 1024**2, 2),
                }), flush=True)
                next_report += GIB
    return digest.hexdigest()


def _hash_model_tree_once(root: Path, *, progress: bool) -> tuple[list[dict[str, Any]], str]:
    """Match the pinned evaluator's tree_sha algorithm in one file pass."""
    tree_digest = hashlib.sha256()
    rows: list[dict[str, Any]] = []
    for path in sorted(item for item in root.iterdir() if item.is_file()):
        relative = path.relative_to(root).as_posix().encode("utf-8")
        size = path.stat().st_size
        tree_digest.update(len(relative).to_bytes(8, "big"))
        tree_digest.update(relative)
        tree_digest.update(size.to_bytes(8, "big"))
        file_digest = hashlib.sha256()
        total = 0
        next_report = GIB
        started = time.monotonic()
        with path.open("rb") as stream:
            while True:
                block = stream.read(8 * 1024 * 1024)
                if not block:
                    break
                file_digest.update(block)
                tree_digest.update(block)
                total += len(block)
                if progress and path.name == "model.safetensors" and total >= next_report:
                    elapsed = max(time.monotonic() - started, 1e-6)
                    print(json.dumps({
                        "event": "model_hash_progress",
                        "file": str(path),
                        "bytes_read": total,
                        "bytes_total": size,
                        "mib_per_sec": round(total / elapsed / 1024**2, 2),
                    }), flush=True)
                    next_report += GIB
        if total != size:
            raise EvalGateError(f"file size changed while hashing Step3 export: {relative.decode()}")
        rows.append({"path": relative.decode("utf-8"), "size_bytes": size, "sha256": file_digest.hexdigest()})
    return rows, tree_digest.hexdigest()


def _read_json(path: Path) -> dict[str, Any]:
    try:
        value = json.loads(path.read_text(encoding="utf-8"))
    except Exception as exc:
        raise EvalGateError(f"invalid JSON: {path}: {type(exc).__name__}: {exc}") from exc
    if not isinstance(value, dict):
        raise EvalGateError(f"expected a JSON object: {path}")
    return value


def _verify_gpu_runtime_qualification(
    config: dict[str, Any], *, evidence_dir: Path | None = None
) -> dict[str, Any] | None:
    """Bind R4 to the immutable, already-passed Q4 GPU/worker qualification.

    `evidence_dir` is only for local regression tests over the copied, hashed
    Q4 artifacts. Production always reads the original Q4 run root on server.
    """
    identity = RUN_IDENTITIES.get(config.get("run_id"))
    if identity is None:
        raise EvalGateError("cannot bind runtime qualification for an unknown run identity")
    if not identity["runtime_qualification_required"]:
        return None
    if config.get("gpu_runtime_qualification") != Q4_RUNTIME_QUALIFICATION:
        raise EvalGateError("R4 Q4 runtime qualification binding differs from the accepted evidence identity")

    if evidence_dir is None:
        root = Path(Q4_RUNTIME_QUALIFICATION["run_root"])
        if root.is_symlink() or not root.is_dir() or root.resolve(strict=True) != root:
            raise EvalGateError("Q4 runtime qualification root is missing, indirect, or noncanonical")
        claim_path = root / "status" / "GPU_RUNTIME_QUAL_CLAIM.json"
        receipt_path = root / "MODEL_ENGINE_STARTUP_RECEIPT.json"
        worker_map_path = root / "GPU_UUID_WORKER_MAP.json"
        evidence_root = root
    else:
        evidence_root = evidence_dir
        if evidence_root.is_symlink() or not evidence_root.is_dir():
            raise EvalGateError("Q4 test evidence directory is missing or indirect")
        claim_path = evidence_root / "GPU_RUNTIME_QUAL_CLAIM.json"
        receipt_path = evidence_root / "MODEL_ENGINE_STARTUP_RECEIPT.json"
        worker_map_path = evidence_root / "GPU_UUID_WORKER_MAP.json"

    paths = {
        "claim": claim_path,
        "receipt": receipt_path,
        "worker_map": worker_map_path,
    }
    digests = {
        "claim": Q4_RUNTIME_QUALIFICATION["claim_file_sha256"],
        "receipt": Q4_RUNTIME_QUALIFICATION["receipt_sha256"],
        "worker_map": Q4_RUNTIME_QUALIFICATION["worker_map_sha256"],
    }
    for name, path in paths.items():
        if path.is_symlink() or not path.is_file() or sha256_file(path) != digests[name]:
            raise EvalGateError(f"Q4 {name} artifact is missing, indirect, or has a frozen SHA256 mismatch")

    claim = _read_json(claim_path)
    receipt = _read_json(receipt_path)
    worker_map = _read_json(worker_map_path)
    if (
        claim.get("schema") != "STEP3_GPU_RUNTIME_QUAL_CLAIM_V1"
        or claim.get("status") != "CLAIMED_ONE_ENGINE_INITIALIZATION"
        or claim.get("run_id") != Q4_RUNTIME_QUALIFICATION["run_id"]
        or claim.get("config_sha256") != Q4_RUNTIME_QUALIFICATION["config_sha256"]
        or claim.get("authorization_issue_comment_id") != 6405141597
        or claim.get("no_generation_no_eval_no_training") is not True
        or claim.get("no_retry_or_resume") is not True
    ):
        raise EvalGateError("Q4 claim identity, authorization, or scope does not match its frozen contract")
    execution = claim.get("execution", {})
    model = claim.get("model", {})
    if (
        execution.get("commit") != Q4_RUNTIME_QUALIFICATION["execution_commit"]
        or execution.get("branch") != Q4_RUNTIME_QUALIFICATION["execution_branch"]
        or execution.get("clean") is not True
        or model.get("model_path") != config["model"]["path"]
        or model.get("weights_sha256") != Q4_RUNTIME_QUALIFICATION["model_weights_sha256"]
        or model.get("export_manifest_sha256") != Q4_RUNTIME_QUALIFICATION["export_manifest_sha256"]
    ):
        raise EvalGateError("Q4 claim does not bind the frozen Step3 model or clean Q4 execution")
    expected_engine = {
        "model": config["model"]["path"],
        "dtype": "bfloat16",
        "tensor_parallel_size": 4,
        "max_model_len": 36608,
        "gpu_memory_utilization": 0.4,
        "max_num_seqs": 4,
        "max_num_batched_tokens": 4096,
        "enable_chunked_prefill": True,
        "enable_prefix_caching": False,
        "enforce_eager": True,
        "trust_remote_code": False,
    }
    claim_engine = claim.get("engine", {})
    if any(claim_engine.get(key) != value for key, value in expected_engine.items()):
        raise EvalGateError("Q4 claim engine arguments differ from the frozen DEV40 runtime")
    expected_effective_engine = {
        **expected_engine,
        "dtype": "torch.bfloat16",
        "distributed_executor_backend": "mp",
    }
    if (
        receipt.get("schema") != "STEP3_GPU_RUNTIME_QUAL_MODEL_ENGINE_STARTUP_V1"
        or receipt.get("status") != "GPU_RUNTIME_QUAL_PASS"
        or receipt.get("run_id") != Q4_RUNTIME_QUALIFICATION["run_id"]
        or receipt.get("claim_sha256") != Q4_RUNTIME_QUALIFICATION["claim_sha256"]
        or receipt.get("model_path") != config["model"]["path"]
        or receipt.get("model_weights_sha256") != Q4_RUNTIME_QUALIFICATION["model_weights_sha256"]
        or receipt.get("engine_ready") is not True
        or receipt.get("effective_engine_config") != expected_effective_engine
        or receipt.get("cleanup_error") is not None
        or receipt.get("owned_child_processes_remaining") != []
        or receipt.get("foreign_gpu_processes_after_shutdown") != []
        or any(receipt.get(key) != 0 for key in ("generation_calls", "terminal_calls", "verifier_calls", "dev40_slots"))
    ):
        raise EvalGateError("Q4 engine receipt is incomplete, out of scope, or differs from the frozen runtime")

    authorized_uuids = list(config["resources"]["gpu_uuids"])
    if (
        worker_map.get("schema") != "STEP3_GPU_RUNTIME_QUAL_UUID_WORKER_MAP_V1"
        or worker_map.get("mapping_status") != "VERIFIED"
        or worker_map.get("unauthorized_gpu_used") is not False
        or worker_map.get("authorized_gpu_uuids") != authorized_uuids
        or worker_map.get("cuda_visible_devices") != "0,1,2,3"
        or receipt.get("worker_uuid_mapping") != worker_map
    ):
        raise EvalGateError("Q4 worker UUID map is not the verified, authorized mapping")
    cuda_map = worker_map.get("cuda_local_index_to_uuid")
    workers = worker_map.get("vllm_tensor_parallel_worker_map")
    if not isinstance(cuda_map, list) or not isinstance(workers, list) or len(cuda_map) != 4 or len(workers) != 4:
        raise EvalGateError("Q4 does not contain exactly four CUDA devices and TP workers")
    for index, expected_uuid in enumerate(authorized_uuids):
        cuda_row = cuda_map[index]
        worker = workers[index]
        nvml_rows = worker.get("nvml_process_rows")
        if (
            cuda_row.get("local_cuda_index") != index
            or cuda_row.get("uuid") != expected_uuid
            or worker.get("rank") != index
            or worker.get("logical_tp_rank") != index
            or worker.get("local_rank") != index
            or worker.get("cuda_device") != index
            or worker.get("cuda_uuid") != expected_uuid
            or worker.get("cuda_uuid_canonical") != expected_uuid
            or worker.get("cuda_visible_devices") != "0,1,2,3"
            or type(worker.get("pid")) is not int
            or worker["pid"] <= 0
            or not isinstance(nvml_rows, list)
            or len(nvml_rows) != 1
            or nvml_rows[0].get("pid") != worker["pid"]
            or nvml_rows[0].get("gpu_uuid") != expected_uuid
        ):
            raise EvalGateError(f"Q4 worker/NVML physical identity cross-check failed at TP rank {index}")

    return {
        "status": "GPU_RUNTIME_QUAL_PASS",
        "run_id": Q4_RUNTIME_QUALIFICATION["run_id"],
        "execution_commit": Q4_RUNTIME_QUALIFICATION["execution_commit"],
        "config_sha256": Q4_RUNTIME_QUALIFICATION["config_sha256"],
        "claim_sha256": Q4_RUNTIME_QUALIFICATION["claim_sha256"],
        "evidence_sha256": digests,
        "evidence_root": str(evidence_root),
        "model_weights_sha256": Q4_RUNTIME_QUALIFICATION["model_weights_sha256"],
        "worker_mapping": "VERIFIED_TP0_TO_TP3_WITH_NVML_PID_CROSSCHECK",
        "effective_engine_config": expected_effective_engine,
    }


def validate_config(config: dict[str, Any]) -> None:
    if config.get("schema") != "TASK117_V12_STEP3_DEV40_CONFIG_V1":
        raise EvalGateError("unexpected Step3 DEV40 config schema")
    identity = RUN_IDENTITIES.get(config.get("run_id"))
    if identity is None:
        raise EvalGateError("run ID differs from the authorized Step3 DEV40 identities")
    if config.get("run_root") != identity["run_root"]:
        raise EvalGateError("run root differs from the authorized independent output root")
    execution = config.get("execution", {})
    if execution.get("branch", identity["branch"]) != identity["branch"]:
        raise EvalGateError("execution branch differs from the authorized run identity")
    model = config["model"]
    expected_model = {
        "path": "/mnt/data/ywj/task117_v12_step3_export_20261025/export/global_step_3",
        "weights_file": "model.safetensors",
        "weights_bytes": 32762987816,
        "weights_sha256": "2f4e6e4bbbbf713623b2d684808e106db6e459401a782c15d8eca0b4950c88a8",
        "export_manifest": "/mnt/data/ywj/task117_v12_step3_export_20261025/export/global_step_3/step3_export_manifest.json",
        "export_manifest_sha256": "dbae89a29bd27e4ae97bd2e676be1889abe5a0982e7e761baffeb7a6ace7758e",
        "global_step": 3,
        "saved_dtype": "float32",
        "runtime_dtype": "bfloat16",
        "init_identity_status": "INIT_IDENTITY_UNPROVEN",
    }
    if any(model.get(key) != value for key, value in expected_model.items()):
        raise EvalGateError("model path is not the frozen Step3 export")
    expected_task86 = {
        "root": "/mnt/data/ywj/task86_sft_grpo_20261018",
        "paired_manifest": "/mnt/data/ywj/task86_sft_grpo_20261018/manifests/task86_m0_m2_eval_manifest_v1.json",
        "paired_manifest_sha256": "abe54595a3d746c5e8259169257c68f11931ad0896c3a236348651ea8d5f96d4",
        "harness": "/mnt/data/ywj/task86_sft_grpo_20261018/cpu_templatefix_m0m2_eval_25f732e/task86_paired_eval.py",
        "harness_sha256": "3807279904802829709846ed27d7f085ebf054f167e12ee86e018764e03e24f4",
        "preflight_helper": "/mnt/data/ywj/task86_sft_grpo_20261018/cpu_templatefix_m0m2_eval_25f732e/recovery03/task86_grpo_preflight.py",
        "preflight_helper_sha256": "b950f79feed56c1a9704a192d9f0a8f01aff3754e1cffe8032dae5db4d5e70e9",
        "evaluator_core": "/mnt/data/ywj/formal_v23_monday_n36_pilot_20260926/recovery/post_incident_n20_20260927/training/seed17_n20_controlled_20260927/runtime/n20_exec/n20_hindsight_rlsd_final_checkpoint_eval_20260928.py",
        "evaluator_core_sha256": "bc0c990c4da9c7eeb97e2ebcbacba3760f8555180281b4ab3cb47764ad9bb272",
        "termigen_adapter": "/mnt/data/ywj/formal_v23_monday_n36_pilot_20260926/recovery/post_incident_n20_20260927/training/seed17_n20_controlled_20260927/runtime/n20_exec/n20_termigen_adapter.py",
        "termigen_adapter_sha256": "f05141d75669f198bb4425dadabbb1628db84b5a521358075ce767d29fa70051",
    }
    if any(config["task86"].get(key) != value for key, value in expected_task86.items()):
        raise EvalGateError("Task86 harness/core/data/environment identity differs from the authorization")
    evaluation = config["evaluation"]
    expected = {
        "task_count": 10,
        "slot_count": 40,
        "seeds": [311, 313],
        "slots": [0, 1],
        "max_turns": 8,
        "max_input_tokens": 36608,
        "max_generate_tokens_per_turn": 4096,
        "max_environment_output_chars": 20000,
        "max_model_calls": 320,
        "tensor_parallel_size": 4,
        "dtype": "bfloat16",
        "gpu_memory_utilization": 0.4,
        "max_num_seqs": 4,
        "max_num_batched_tokens": 4096,
        "enable_chunked_prefill": True,
        "enable_prefix_caching": False,
        "enforce_eager": True,
        "trust_remote_code": False,
        "hub_access": False,
    }
    for key, value in expected.items():
        if evaluation.get(key) != value:
            raise EvalGateError(f"frozen evaluation field mismatch: {key}")
    if evaluation.get("sampling") != {
        "temperature": 0,
        "top_p": 1,
        "top_k": -1,
        "min_p": 0,
        "stop": ["</command>", "</action>"],
        "include_stop_str_in_output": True,
    }:
        raise EvalGateError("frozen decode parameters differ")
    resources = config["resources"]
    if resources.get("gpu_indices") != [0, 1, 2, 3] or resources.get("gpu_uuids") != [
        "GPU-76a1c4d1-4f62-4d52-081d-0d3406025924",
        "GPU-acf45575-d38e-c4f6-eff6-6eb5639971d7",
        "GPU-a5a1b54a-771d-5aaf-b0da-4d0d660d9c39",
        "GPU-73ef710e-5c90-9bda-cd02-40f0295154ec",
    ]:
        raise EvalGateError("resource request is not the authorized four-GPU set")
    if (
        resources.get("ram_min_bytes") != 137438953472
        or resources.get("disk_reservation_bytes") != 137438953472
        or resources.get("disk_guard_bytes") != 68719476736
        or resources.get("disk_min_free_bytes") != 206158430208
    ):
        raise EvalGateError("RAM or disk reserve is below the frozen preclaim threshold")
    if resources.get("disk_min_free_bytes") != resources.get("disk_reservation_bytes", 0) + resources.get("disk_guard_bytes", 0):
        raise EvalGateError("disk reserve and guard arithmetic mismatch")
    authorization = config["authorization"]
    if (
        authorization.get("issue_comment_id") != identity["authorization_issue_comment_id"]
        or authorization.get("issue_url") != identity["authorization_issue_url"]
    ):
        raise EvalGateError("config is not bound to the accepted Supervisor authorization")
    if authorization.get("scope") != "one fresh Step3 fixed-DEV40 evaluation; 4 exclusive RTX4090; no training; no retry or resume":
        raise EvalGateError("authorization scope must prohibit retry and resume")
    if identity["runtime_qualification_required"]:
        qualification = config.get("gpu_runtime_qualification")
        if qualification != Q4_RUNTIME_QUALIFICATION:
            raise EvalGateError("R4 must bind the accepted Q4 runtime qualification identity and evidence hashes")
    elif config.get("gpu_runtime_qualification") is not None:
        raise EvalGateError("R3 identity must not be rebound to a later runtime qualification")


def validate_slot_grid(entries: list[dict[str, Any]]) -> None:
    if len(entries) != 40:
        raise EvalGateError(f"expected 40 frozen DEV40 entries, got {len(entries)}")
    orders = [int(row.get("order", -1)) for row in entries]
    observed = [(str(row.get("task_id", "")), int(row.get("seed", -1)), int(row.get("slot", -1))) for row in entries]
    task_ids = list(dict.fromkeys(task for task, _, _ in observed))
    expected = [(task, seed, slot) for task in task_ids for seed, slot in ((311, 0), (311, 1), (313, 0), (313, 1))]
    if len(task_ids) != 10 or orders != list(range(40)) or observed != expected or len(set(observed)) != 40:
        raise EvalGateError("DEV40 order is not 10 tasks × seeds 311/313 × slots 0/1")


def validate_isolation(config: dict[str, Any]) -> tuple[Path, Path, Path]:
    root = Path(config["run_root"])
    model = Path(config["model"]["path"])
    if root.exists() or root.is_symlink():
        raise EvalGateError(f"fresh DEV40 output root already exists; no resume/reuse: {root}")
    if model.resolve(strict=True) == root.resolve(strict=False) or model.resolve(strict=True).is_relative_to(root.resolve(strict=False)):
        raise EvalGateError("DEV40 output overlaps the frozen Step3 model tree")
    claim = root / "status" / "DEV40_CLAIM.json"
    run_dir = root / "run"
    if claim.exists() or claim.is_symlink() or run_dir.exists() or run_dir.is_symlink():
        raise EvalGateError("DEV40 claim or run directory already exists; no retry or resume")
    if not root.parent.is_dir() or root.parent.is_symlink():
        raise EvalGateError("independent output parent is absent or indirect")
    return root, claim, run_dir


def _git_identity(expected_commit: str, expected_branch: str) -> dict[str, str]:
    def run(args: list[str]) -> str:
        result = subprocess.run(args, cwd=REPO_ROOT, check=True, text=True, capture_output=True)
        return result.stdout.strip()

    commit = run(["git", "rev-parse", "HEAD"])
    branch = run(["git", "branch", "--show-current"])
    dirty = run(["git", "status", "--porcelain=v1", "--untracked-files=normal"])
    if commit != expected_commit or branch != expected_branch or dirty:
        raise EvalGateError(f"execution checkout identity mismatch: commit={commit}, branch={branch}, dirty={bool(dirty)}")
    return {"commit": commit, "branch": branch, "clean": "true"}


def _load_harness_and_core(config: dict[str, Any]) -> tuple[Any, Any, dict[str, Any], Any]:
    task86 = config["task86"]
    harness_path = Path(task86["harness"])
    if sha256_file(harness_path) != task86["harness_sha256"]:
        raise EvalGateError("pinned Task86 harness SHA256 mismatch")
    recovery = harness_path.parent / "recovery03"
    if str(recovery) not in sys.path:
        sys.path.insert(0, str(recovery))
    spec = importlib.util.spec_from_file_location("step3_pinned_task86_harness", harness_path)
    if spec is None or spec.loader is None:
        raise EvalGateError("cannot import pinned Task86 harness")
    harness = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = harness
    spec.loader.exec_module(harness)
    helper_path = Path(harness.task86_pf.__file__).resolve()
    if helper_path != (recovery / "task86_grpo_preflight.py").resolve() or sha256_file(helper_path) != task86["preflight_helper_sha256"]:
        raise EvalGateError("pinned Task86 preflight helper identity mismatch")
    core = harness._import_eval_core()
    if Path(core.__file__).resolve() != Path(task86["evaluator_core"]).resolve():
        raise EvalGateError("Task86 harness imported an unexpected evaluator core")
    if sha256_file(Path(core.__file__).resolve()) != task86["evaluator_core_sha256"]:
        raise EvalGateError("pinned Task86 evaluator core SHA256 mismatch")
    runtime = core.prepare_checkpoint_eval_runtime()
    adapter = importlib.import_module("n20_termigen_adapter")
    adapter_path = Path(adapter.__file__).resolve()
    if adapter_path != Path(task86["termigen_adapter"]).resolve() or sha256_file(adapter_path) != task86["termigen_adapter_sha256"]:
        raise EvalGateError("pinned TermiGen adapter identity mismatch")
    if runtime.get("python_version") != "3.12.14":
        raise EvalGateError(f"unexpected server Python version: {runtime.get('python_version')}")
    return harness, core, runtime, adapter


def _verify_small_model_identity(config: dict[str, Any], *, hash_weights: bool) -> dict[str, Any]:
    spec = config["model"]
    root = Path(spec["path"])
    if not root.is_dir() or root.is_symlink() or root.resolve(strict=True) != root:
        raise EvalGateError("Step3 export path is missing, symlinked, or noncanonical")
    file_rows: list[dict[str, Any]] = []
    direct = sorted(root.iterdir(), key=lambda path: path.name)
    expected_names = set(METADATA_FILES) | {"model.safetensors", "step3_export_manifest.json"}
    if {p.name for p in direct} != expected_names or any(not p.is_file() or p.is_symlink() for p in direct):
        raise EvalGateError("Step3 export file inventory differs from the accepted standalone HF export")
    export_manifest_path = Path(spec["export_manifest"])
    export_manifest_sha = sha256_file(export_manifest_path)
    if export_manifest_path.resolve(strict=True) != (root / "step3_export_manifest.json").resolve(strict=True) or export_manifest_sha != spec["export_manifest_sha256"]:
        raise EvalGateError("Step3 export manifest path/hash mismatch")
    export_manifest = _read_json(export_manifest_path)
    if (
        export_manifest.get("schema") != "TASK117_V12_STEP3_HF_EXPORT_V1"
        or export_manifest.get("global_step") != 3
        or export_manifest.get("tensor_count") != 399
        or export_manifest.get("tensor_dtype") != "float32"
        or export_manifest.get("weights_file") != "model.safetensors"
        or export_manifest.get("weights_sha256") != spec["weights_sha256"]
        or export_manifest.get("init_identity_status") != "INIT_IDENTITY_UNPROVEN"
    ):
        raise EvalGateError("Step3 export manifest contents differ from accepted global_step_3 export")
    metadata_hashes = export_manifest.get("metadata_file_sha256", {})
    if set(metadata_hashes) != set(METADATA_FILES):
        raise EvalGateError("Step3 export manifest metadata inventory is incomplete or unexpected")
    weights_path = root / spec["weights_file"]
    size = weights_path.stat().st_size
    if size != spec["weights_bytes"]:
        raise EvalGateError(f"Step3 weight size mismatch: {size}")
    if hash_weights:
        file_rows, tree_sha = _hash_model_tree_once(root, progress=True)
        by_name = {row["path"]: row["sha256"] for row in file_rows}
        for name in METADATA_FILES:
            if by_name.get(name) != metadata_hashes[name]:
                raise EvalGateError(f"Step3 metadata hash mismatch: {name}")
        weights_sha = by_name.get(spec["weights_file"])
        if weights_sha != spec["weights_sha256"]:
            raise EvalGateError("Step3 model.safetensors SHA256 mismatch")
        if by_name.get("step3_export_manifest.json") != export_manifest_sha:
            raise EvalGateError("Step3 export manifest changed during preclaim hashing")
    else:
        for name in METADATA_FILES:
            path = root / name
            digest = sha256_file(path)
            if digest != metadata_hashes[name]:
                raise EvalGateError(f"Step3 metadata hash mismatch: {name}")
            file_rows.append({"path": name, "size_bytes": path.stat().st_size, "sha256": digest})
        file_rows.append({"path": "step3_export_manifest.json", "size_bytes": export_manifest_path.stat().st_size, "sha256": export_manifest_sha})
        weights_sha = None
        tree_sha = None
    config_json = _read_json(root / "config.json")
    if config_json.get("model_type") != "qwen3" or config_json.get("architectures") != ["Qwen3ForCausalLM"]:
        raise EvalGateError("Step3 HF config is not the pinned Qwen3ForCausalLM architecture")
    config_sha = next(row["sha256"] for row in file_rows if row["path"] == "config.json")
    return {
        "role": "TASK117_V12_STEP3_GLOBAL_STEP_3",
        "path": str(root),
        "global_step": 3,
        "init_identity_status": "INIT_IDENTITY_UNPROVEN",
        "saved_dtype": "float32",
        "runtime_dtype": "bfloat16",
        "weights_path": str(weights_path),
        "weights_bytes": size,
        "weights_sha256": weights_sha if hash_weights else spec["weights_sha256"],
        "export_manifest_sha256": export_manifest_sha,
        "config_sha256": config_sha,
        "tensor_count": 399,
        "parameter_count": 8190735360,
        "file_inventory_sha256": tree_sha,
        "files": file_rows,
    }


def _load_task86_schedule(harness: Any, core: Any, config: dict[str, Any]) -> tuple[dict[str, Any], dict[str, Any], dict[str, dict[str, Any]], list[dict[str, Any]], dict[str, Any]]:
    task86 = config["task86"]
    paired_path = Path(task86["paired_manifest"])
    if sha256_file(paired_path) != task86["paired_manifest_sha256"]:
        raise EvalGateError("frozen Task86 paired manifest SHA256 mismatch")
    split, old_eval, rows, old_entries_by_task = harness._load_rows_and_manifests()
    source_manifest = _read_json(paired_path)
    harness.validate_task86_schedule(split["heldout_eval_task_ids"], split["eval_rollout_manifest"])
    rebuilt = harness._build_eval_manifest(split, old_eval, rows, old_entries_by_task, source_manifest["models"])
    if rebuilt.get("entries") != source_manifest.get("entries"):
        raise EvalGateError("reconstructed Task86 schedule differs from the frozen 40-slot manifest")
    entries = rebuilt["entries"]
    validate_slot_grid(entries)
    if len(split.get("heldout_eval_task_ids", [])) != 10:
        raise EvalGateError("frozen Task86 held-out task count is not ten")
    evaluation = config["evaluation"]
    source_evaluation = source_manifest.get("evaluation", {})
    if (
        source_evaluation.get("sampling") != evaluation["sampling"]
        or source_evaluation.get("horizon_turns") != evaluation["max_turns"]
        or source_evaluation.get("max_input_tokens") != evaluation["max_input_tokens"]
        or source_evaluation.get("max_generate_tokens_per_turn") != evaluation["max_generate_tokens_per_turn"]
        or source_evaluation.get("max_environment_output_chars") != evaluation["max_environment_output_chars"]
    ):
        raise EvalGateError("Step3 evaluation config differs from frozen Task86 sampling/context/horizon contract")
    runtime_contract = {
        "dtype": evaluation["dtype"],
        "tensor_parallel_size": evaluation["tensor_parallel_size"],
        "gpu_memory_utilization": evaluation["gpu_memory_utilization"],
        "max_num_seqs": evaluation["max_num_seqs"],
        "max_num_batched_tokens": evaluation["max_num_batched_tokens"],
        "enable_chunked_prefill": evaluation["enable_chunked_prefill"],
        "enable_prefix_caching": evaluation["enable_prefix_caching"],
        "enforce_eager": evaluation["enforce_eager"],
        "trust_remote_code": evaluation["trust_remote_code"],
        "trajectory_count_per_model": evaluation["slot_count"],
        "max_model_calls_per_condition": evaluation["max_model_calls"],
        "optimizer_updates": 0,
        "critic_calls": 0,
        "teacher_forwards": 0,
    }
    for key, expected_value in runtime_contract.items():
        if source_evaluation.get(key) != expected_value:
            raise EvalGateError(f"Step3 vLLM runtime differs from frozen Task86 setting: {key}")
    for name in ("M0", "M2"):
        expected_model = harness.EXPECTED_MODELS[name]
        manifest_model = source_manifest.get("models", {}).get(name, {})
        if (
            manifest_model.get("path") != str(expected_model["path"])
            or manifest_model.get("tree_sha256") != expected_model["tree_sha256"]
            or manifest_model.get("config_sha256") != expected_model["config_sha256"]
        ):
            raise EvalGateError(f"frozen Task86 {name} model identity differs from its harness")
    return split, old_eval, rows, entries, source_manifest


def _verify_tokenizer_and_decode(
    config: dict[str, Any],
    harness: Any,
    split: dict[str, Any],
    rows: dict[str, dict[str, Any]],
    *,
    construct_vllm_sampling_params: bool = True,
) -> dict[str, Any]:
    os.environ["HF_HUB_OFFLINE"] = "1"
    os.environ["TRANSFORMERS_OFFLINE"] = "1"
    from transformers import AutoTokenizer
    from formal_v22_stage0a_action_format import ModeAwareTokenizer
    if construct_vllm_sampling_params:
        from vllm import SamplingParams

    step3_root = Path(config["model"]["path"])
    baseline_root = Path(harness.EXPECTED_MODELS["M0"]["path"])
    step3_raw = AutoTokenizer.from_pretrained(str(step3_root), local_files_only=True, use_fast=True, trust_remote_code=False)
    baseline_raw = AutoTokenizer.from_pretrained(str(baseline_root), local_files_only=True, use_fast=True, trust_remote_code=False)
    step3_raw.padding_side = "left"
    baseline_raw.padding_side = "left"
    for name in TOKENIZER_COMPARE_FILES:
        if sha256_file(step3_root / name) != sha256_file(baseline_root / name):
            raise EvalGateError(f"Step3 and frozen Task86 tokenizer/template differ: {name}")
    if (
        step3_raw.get_vocab() != baseline_raw.get_vocab()
        or step3_raw.get_added_vocab() != baseline_raw.get_added_vocab()
        or step3_raw.special_tokens_map != baseline_raw.special_tokens_map
        or step3_raw.chat_template != baseline_raw.chat_template
    ):
        raise EvalGateError("Step3 tokenizer vocabulary or chat template differs from frozen Task86 tokenizer")
    tokenizers = {
        "step3": ModeAwareTokenizer(step3_raw, "current_thinking"),
        "baseline": ModeAwareTokenizer(baseline_raw, "current_thinking"),
    }
    lengths = []
    for task_id in split["heldout_eval_task_ids"]:
        prompt = rows[task_id]["prompt"]
        step3_ids = tokenizers["step3"].apply_chat_template(prompt, add_generation_prompt=False, tokenize=True)
        baseline_ids = tokenizers["baseline"].apply_chat_template(prompt, add_generation_prompt=False, tokenize=True)
        if step3_ids != baseline_ids:
            raise EvalGateError(f"Step3 prompt token IDs differ from frozen Task86 tokenizer: {task_id}")
        if not step3_ids or len(step3_ids) > config["evaluation"]["max_input_tokens"]:
            raise EvalGateError(f"frozen prompt length outside the accepted input budget: {task_id}")
        lengths.append(len(step3_ids))
    if construct_vllm_sampling_params:
        SamplingParams(
            temperature=0.0,
            top_p=1.0,
            top_k=-1,
            min_p=0.0,
            max_tokens=config["evaluation"]["max_generate_tokens_per_turn"],
            stop=config["evaluation"]["sampling"]["stop"],
            include_stop_str_in_output=True,
            seed=311,
        )
    return {
        "tokenizer": "Qwen3 AutoTokenizer + ModeAwareTokenizer(current_thinking)",
        "matched_prompts": len(lengths),
        "min_prompt_tokens": min(lengths),
        "max_prompt_tokens": max(lengths),
        "sampling_params_constructed": construct_vllm_sampling_params,
        "sampling_config_validated_from_frozen_config": True,
    }


def _verify_static_environments(config: dict[str, Any], core: Any, split: dict[str, Any], rows: dict[str, dict[str, Any]], old_eval: dict[str, Any]) -> dict[str, Any]:
    checked_sifs: set[str] = set()
    checked_sources: set[str] = set()
    for task_id in split["heldout_eval_task_ids"]:
        info = rows[task_id].get("extra_info") or {}
        entries = [entry for entry in old_eval["entries"] if entry.get("task_id") == task_id]
        if len(entries) != 2:
            raise EvalGateError(f"expected two frozen environment identities per task: {task_id}")
        entry = entries[0]
        sif = Path(entry["sif_path"])
        source = Path(entry["source_path"])
        if not sif.is_file() or sif.is_symlink() or sif.stat().st_size != int(entry["sif_bytes"]):
            raise EvalGateError(f"frozen SIF missing or size mismatch: {task_id}")
        if core.sha_file(sif) != entry["sif_sha256"]:
            raise EvalGateError(f"frozen SIF SHA256 mismatch: {task_id}")
        if not source.is_dir() or source.is_symlink() or core.tree_sha(source) != entry["source_tree_sha256"]:
            raise EvalGateError(f"frozen task source tree SHA256 mismatch: {task_id}")
        if not Path(info.get("tests_path", "")).is_dir() or not os.access(info.get("apptainer_path", ""), os.X_OK):
            raise EvalGateError(f"frozen verifier or Apptainer unavailable: {task_id}")
        if int(info.get("agent_timeout_sec", 0)) != 300 or int(info.get("verifier_timeout_sec", 0)) != int(entry["verifier_timeout_sec"]):
            raise EvalGateError(f"frozen Task86 timeout identity mismatch: {task_id}")
        checked_sifs.add(task_id)
        checked_sources.add(task_id)
    if len(checked_sifs) != 10 or len(checked_sources) != 10:
        raise EvalGateError("expected exactly ten unique SIF and source-tree identities")
    return {"checked_sifs": len(checked_sifs), "checked_source_trees": len(checked_sources)}


def _gpu_snapshot(config: dict[str, Any]) -> dict[str, Any]:
    query = subprocess.run(
        ["nvidia-smi", "--query-gpu=index,name,uuid,memory.used,utilization.gpu", "--format=csv,noheader,nounits"],
        check=True, capture_output=True, text=True,
    )
    all_devices: dict[str, dict[str, Any]] = {}
    for line in query.stdout.splitlines():
        if line.strip():
            parts = [part.strip() for part in line.split(",")]
            if len(parts) != 5:
                raise EvalGateError("cannot parse nvidia-smi inventory")
            index = int(parts[0])
            all_devices[str(index)] = {"index": index, "name": parts[1], "uuid": parts[2], "memory_used_mib": int(parts[3]), "utilization_percent": int(parts[4])}
    if len(all_devices) != 8:
        raise EvalGateError(f"expected eight host GPUs, observed {len(all_devices)}")
    selected = []
    expected_pairs = list(zip(config["resources"]["gpu_indices"], config["resources"]["gpu_uuids"], strict=True))
    for index, uuid in expected_pairs:
        device = all_devices.get(str(index))
        if device is None or device["uuid"] != uuid or "4090" not in device["name"]:
            raise EvalGateError(f"authorized GPU identity mismatch at index {index}")
        if device["memory_used_mib"] != 0 or device["utilization_percent"] > 5:
            raise EvalGateError(f"authorized GPU is not exclusively available: index={index}, memory={device['memory_used_mib']}, util={device['utilization_percent']}")
        selected.append(device)
    processes = subprocess.run(
        ["nvidia-smi", "--query-compute-apps=gpu_uuid,pid,process_name,used_memory", "--format=csv,noheader,nounits"],
        check=True, capture_output=True, text=True,
    )
    selected_uuids = set(config["resources"]["gpu_uuids"])
    competing = []
    for line in processes.stdout.splitlines():
        if not line.strip():
            continue
        parts = [part.strip() for part in line.split(",", 3)]
        if len(parts) >= 2 and parts[0] in selected_uuids:
            competing.append(line.strip())
    if competing:
        raise EvalGateError("compute process is using an authorized GPU: " + "; ".join(competing))
    return {"selected_devices": selected, "selected_compute_processes": [], "all_host_devices": all_devices}


def _resource_snapshot(config: dict[str, Any]) -> dict[str, Any]:
    memory_available = None
    with Path("/proc/meminfo").open() as handle:
        for line in handle:
            if line.startswith("MemAvailable:"):
                memory_available = int(line.split()[1]) * 1024
                break
    if memory_available is None or memory_available < config["resources"]["ram_min_bytes"]:
        raise EvalGateError(f"available RAM below 128 GiB guard: {memory_available}")
    disk = shutil.disk_usage(Path(config["run_root"]).parent)
    if disk.free < config["resources"]["disk_min_free_bytes"]:
        raise EvalGateError(f"/mnt/data free space below 192 GiB reserve+guard: {disk.free}")
    return {
        "ram_available_bytes": memory_available,
        "disk_available_bytes": disk.free,
        "disk_reservation_bytes": config["resources"]["disk_reservation_bytes"],
        "disk_guard_bytes": config["resources"]["disk_guard_bytes"],
        "gpu": _gpu_snapshot(config),
    }


def _resolve_vllm_device_visibility(
    config: dict[str, Any],
    gpu_snapshot: dict[str, Any],
    *,
    runtime_qualification: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Bind authorized UUIDs to decimal IDs accepted by pinned vLLM 0.9.2.

    This verifies the host inventory's index/UUID pairs only. A CPU-only call
    cannot prove that CUDA or a vLLM worker sees the same physical UUID at a
    given runtime ordinal; that needs a separately authorized GPU qualification.
    """
    resources = config.get("resources", {})
    indices = resources.get("gpu_indices")
    uuids = resources.get("gpu_uuids")
    if not isinstance(indices, list) or not isinstance(uuids, list) or not indices or len(indices) != len(uuids):
        raise EvalGateError("authorized GPU index/UUID pairs are malformed")
    if any(type(index) is not int or index < 0 for index in indices) or len(set(indices)) != len(indices):
        raise EvalGateError("authorized GPU indices must be unique non-negative integers")
    if any(not isinstance(uuid, str) or not uuid.startswith("GPU-") for uuid in uuids) or len(set(uuids)) != len(uuids):
        raise EvalGateError("authorized GPU UUIDs must be unique GPU UUID strings")

    inventory = gpu_snapshot.get("all_host_devices")
    if not isinstance(inventory, dict):
        raise EvalGateError("GPU snapshot has no host index/UUID inventory")
    pairs: list[dict[str, Any]] = []
    for index, expected_uuid in zip(indices, uuids, strict=True):
        device = inventory.get(str(index))
        if not isinstance(device, dict) or type(device.get("index")) is not int or device["index"] != index:
            raise EvalGateError(f"GPU snapshot index identity is missing or inconsistent: {index}")
        if device.get("uuid") != expected_uuid:
            raise EvalGateError(f"authorized GPU UUID does not match host inventory at index {index}")
        pairs.append({"host_index": index, "uuid": expected_uuid})

    selected = gpu_snapshot.get("selected_devices")
    if selected is not None:
        if not isinstance(selected, list):
            raise EvalGateError("selected GPU snapshot must be a list")
        observed_pairs = [
            (row.get("index"), row.get("uuid"))
            for row in selected
            if isinstance(row, dict)
        ]
        expected_observed = [(row["host_index"], row["uuid"]) for row in pairs]
        if len(observed_pairs) != len(selected) or observed_pairs != expected_observed:
            raise EvalGateError("selected GPU list differs from the authorized index/UUID order")

    numeric_ids = [str(row["host_index"]) for row in pairs]
    qualified = (
        isinstance(runtime_qualification, dict)
        and runtime_qualification.get("status") == "GPU_RUNTIME_QUAL_PASS"
        and runtime_qualification.get("worker_mapping") == "VERIFIED_TP0_TO_TP3_WITH_NVML_PID_CROSSCHECK"
        and runtime_qualification.get("run_id") == Q4_RUNTIME_QUALIFICATION["run_id"]
        and runtime_qualification.get("model_weights_sha256") == config["model"]["weights_sha256"]
        and runtime_qualification.get("effective_engine_config", {}).get("tensor_parallel_size") == 4
        and runtime_qualification.get("effective_engine_config", {}).get("enforce_eager") is True
    )
    return {
        "cuda_visible_devices": ",".join(numeric_ids),
        "authorized_host_index_uuid_pairs": pairs,
        "vllm_version_contract": "0.9.2 requires decimal CUDA_VISIBLE_DEVICES entries for NVML index conversion",
        "host_uuid_index_mapping": "VERIFIED_FROM_NVIDIA_SMI_SNAPSHOT",
        "cuda_runtime_uuid_mapping": "VERIFIED_BY_Q4_GPU_RUNTIME_QUALIFICATION" if qualified else "NOT_VERIFIED_CPU_ONLY",
        "vllm_worker_uuid_mapping": "VERIFIED_BY_Q4_GPU_RUNTIME_QUALIFICATION" if qualified else "NOT_VERIFIED_CPU_ONLY",
        "runtime_qualification_run_id": runtime_qualification.get("run_id") if qualified else None,
    }


COMPLETED_TRAJECTORY_CONDITION = "TASK117_V12_STEP3_GLOBAL_STEP_3"


def _is_completed_trajectory_row(row: Any) -> bool:
    """Recognize only the pinned Core's canonical completed-slot records."""
    return (
        isinstance(row, dict)
        and row.get("condition") == COMPLETED_TRAJECTORY_CONDITION
        and isinstance(row.get("task_id"), str)
        and bool(row["task_id"])
        and type(row.get("eval_seed")) is int
        and type(row.get("eval_slot")) is int
        and type(row.get("reward")) is int
        and row["reward"] in (0, 1)
        and type(row.get("turn_count")) is int
        and row["turn_count"] >= 0
        and isinstance(row.get("turns"), list)
        and len(row["turns"]) == row["turn_count"]
        and all(isinstance(turn, dict) for turn in row["turns"])
        and isinstance(row.get("termination_cause"), str)
        and bool(row["termination_cause"])
    )


def _read_completed_trajectory_rows(path: Path, *, strict: bool) -> list[dict[str, Any]]:
    """Ignore file-created/event sentinels; optionally reject malformed records."""
    if not path.is_file():
        if strict:
            raise EvalGateError(f"canonical trajectory file is missing: {path}")
        return []
    rows: list[dict[str, Any]] = []
    for line_number, line in enumerate(path.read_text(encoding="utf-8").splitlines(), start=1):
        if not line.strip():
            continue
        try:
            value = json.loads(line)
        except json.JSONDecodeError as exc:
            if strict:
                raise EvalGateError(f"invalid trajectory JSON at line {line_number}: {exc}") from exc
            continue
        if isinstance(value, dict) and value.get("event") == "file_created":
            continue
        if _is_completed_trajectory_row(value):
            rows.append(value)
        elif strict:
            raise EvalGateError(f"non-canonical or incomplete trajectory row at line {line_number}")
    return rows


def _completed_trajectory_count(path: Path) -> int:
    """Count unique completed DEV40 slots, never JSONL initialization events."""
    rows = _read_completed_trajectory_rows(path, strict=False)
    completed_slots = {
        (row["task_id"], row["eval_seed"], row["eval_slot"])
        for row in rows
    }
    return len(completed_slots)


def _check_no_cuda_initialized() -> None:
    import torch

    if torch.cuda.is_initialized():
        raise EvalGateError("CPU-only evaluator check unexpectedly initialized CUDA")


def _assert_string_object_keys(value: Any, *, path: str = "$") -> None:
    """Reject JSON object keys that would silently change type on disk."""
    if isinstance(value, dict):
        for key, item in value.items():
            if not isinstance(key, str):
                raise EvalGateError(
                    f"non-string JSON object key at {path}: {type(key).__name__} {key!r}"
                )
            _assert_string_object_keys(item, path=f"{path}.{key}")
    elif isinstance(value, list):
        for index, item in enumerate(value):
            _assert_string_object_keys(item, path=f"{path}[{index}]")


def _strict_json_diff(expected: Any, actual: Any, *, path: str = '$') -> list[dict[str, Any]]:
    """Return type-sensitive differences between JSON-compatible values."""
    diffs: list[dict[str, Any]] = []
    if type(expected) is not type(actual):
        return [{
            "path": path,
            "kind": "type_mismatch",
            "expected_type": type(expected).__name__,
            "actual_type": type(actual).__name__,
        }]
    if isinstance(expected, dict):
        expected_keys = set(expected)
        actual_keys = set(actual)
        for key in sorted(expected_keys - actual_keys, key=str):
            diffs.append({"path": path, "kind": "missing_key", "key": key})
        for key in sorted(actual_keys - expected_keys, key=str):
            diffs.append({"path": path, "kind": "unexpected_key", "key": key})
        for key in sorted(expected_keys & actual_keys, key=str):
            diffs.extend(_strict_json_diff(expected[key], actual[key], path=f"{path}.{key}"))
        return diffs
    if isinstance(expected, list):
        if len(expected) != len(actual):
            return [{"path": path, "kind": "length_mismatch", "expected": len(expected), "actual": len(actual)}]
        for index, (left, right) in enumerate(zip(expected, actual, strict=True)):
            diffs.extend(_strict_json_diff(left, right, path=f"{path}[{index}]"))
        return diffs
    if expected != actual:
        return [{"path": path, "kind": "value_mismatch", "expected": expected, "actual": actual}]
    return diffs


def _json_normalized(value: Any, *, label: str) -> dict[str, Any] | list[Any] | str | int | float | bool | None:
    _assert_string_object_keys(value, path=label)
    try:
        return json.loads(_json_bytes(value))
    except (TypeError, ValueError) as exc:
        raise EvalGateError(f"{label} cannot be represented as strict JSON: {type(exc).__name__}: {exc}") from exc


def _write_new_json_verified(path: Path, value: Any, *, label: str) -> tuple[str, Any]:
    """Persist one canonical JSON value and verify exact byte/readback identity."""
    canonical = _json_normalized(value, label=label)
    expected_raw = _json_bytes(canonical)
    digest = _write_new_json(path, canonical)
    try:
        actual_raw = path.read_bytes()
        actual = json.loads(actual_raw)
    except Exception as exc:
        raise EvalGateError(f"{label} failed to read back after persistence: {type(exc).__name__}: {exc}") from exc
    diffs = _strict_json_diff(canonical, actual)
    if actual_raw != expected_raw or diffs:
        raise EvalGateError(f"{label} JSON round-trip mismatch: {json.dumps(diffs, sort_keys=True)}")
    if hashlib.sha256(actual_raw).hexdigest() != digest:
        raise EvalGateError(f"{label} persisted SHA256 differs from the written payload")
    return digest, actual


class _CorePreModelBoundaryReached(Exception):
    """Sentinel raised before the pinned Core imports inference/environment code."""


def _probe_pinned_core_pure_prefix(
    stack: dict[str, Any],
    binding_plan: dict[str, Any],
    *,
    preflight_path: Path,
    run_dir: Path,
    preflight: dict[str, Any],
) -> dict[str, Any]:
    """Call the real pinned run_base prelude, stopping at its first inference import."""
    core = stack["core"]
    mutable_names = ("PREFLIGHT_PATH", "RUN_DIR", "DISK_GUARD_BYTES")
    previous = {name: getattr(core, name) for name in mutable_names}
    env_names = (
        "VLLM_USE_V1",
        "VLLM_ENABLE_V1_MULTIPROCESSING",
        "VLLM_ALLOW_INSECURE_SERIALIZATION",
        "VLLM_USE_RAY_SPMD_WORKER",
        "VLLM_USE_RAY_COMPILED_DAG",
        "VLLM_RAY_PER_WORKER_GPUS",
        "PYTORCH_CUDA_ALLOC_CONF",
    )
    environment_before = {name: os.environ.get(name) for name in env_names}
    modules_before = set(sys.modules)
    core.PREFLIGHT_PATH = preflight_path
    core.RUN_DIR = run_dir
    core.DISK_GUARD_BYTES = int(binding_plan["core_values"]["DISK_GUARD_BYTES"])
    import_original = builtins.__import__

    def stop_before_inference_import(name: str, *args: Any, **kwargs: Any) -> Any:
        if name == "transformers":
            raise _CorePreModelBoundaryReached("stopped before transformers/model/environment imports")
        return import_original(name, *args, **kwargs)

    reached = False
    try:
        builtins.__import__ = stop_before_inference_import
        try:
            core.run_base(
                stack["execution_manifest"],
                stack["execution_manifest"]["entries"],
                stack["rows"],
                preflight,
            )
        except _CorePreModelBoundaryReached:
            reached = True
        if not reached:
            raise EvalGateError("pinned Core did not stop at its expected pre-model boundary")
    except EvalGateError:
        raise
    except BaseException as exc:
        raise EvalGateError(
            f"pinned Core pre-model guard rejected the serialized preflight: {type(exc).__name__}: {exc}"
        ) from exc
    finally:
        builtins.__import__ = import_original
        for name, value in environment_before.items():
            if value is None:
                os.environ.pop(name, None)
            else:
                os.environ[name] = value
        for name, value in previous.items():
            setattr(core, name, value)
    if run_dir.exists():
        raise EvalGateError("pinned Core created its run directory before the pre-model boundary")
    new_inference_modules = sorted(
        name for name in set(sys.modules) - modules_before
        if name == "vllm" or name.startswith("vllm.")
        or name == "skyrl_gym" or name.startswith("skyrl_gym.")
    )
    if new_inference_modules:
        raise EvalGateError(f"CPU Core guard unexpectedly imported inference/environment modules: {new_inference_modules}")
    return {
        "status": "PINNED_CORE_PREMODEL_GUARD_PASS",
        "core_sha256": sha256_file(Path(core.__file__).resolve()),
        "checks_executed": [
            "preflight_path_exists",
            "preflight_json_readback",
            "strict_static_identity_comparison",
            "effective_disk_guard_for_saved_and_argument_preflight",
            "run_directory_absent",
        ],
        "stopped_before": "transformers import, tokenizer/model load, vLLM import/engine, SkyRL environment registry/instance, RUN_DIR mkdir, RUN_STARTED write",
        "cuda_initialized": False,
        "model_loaded": False,
        "environment_instantiated": False,
        "claim_created": False,
        "run_directory_created": False,
        "inference_environment_modules_imported": new_inference_modules,
    }


def _cpu_contract(
    config: dict[str, Any],
    *,
    full_preclaim: bool,
    progress: bool = False,
    qualification_proof: dict[str, Any] | None = None,
) -> dict[str, Any]:
    if qualification_proof is None:
        qualification_proof = _verify_gpu_runtime_qualification(config)
    harness, core, runtime, adapter = _load_harness_and_core(config)
    split, old_eval, rows, entries, source_manifest = _load_task86_schedule(harness, core, config)
    model_identity = _verify_small_model_identity(config, hash_weights=full_preclaim)
    tokenizer_result = _verify_tokenizer_and_decode(
        config,
        harness,
        split,
        rows,
        construct_vllm_sampling_params=full_preclaim,
    )
    if full_preclaim:
        environment_result = _verify_static_environments(config, core, split, rows, old_eval)
    else:
        environment_result = {"checked_sifs": 0, "checked_source_trees": 0, "reason": "deferred to fresh run-once preclaim"}
    _check_no_cuda_initialized()
    source_manifest_sha = sha256_file(Path(config["task86"]["paired_manifest"]))
    execution_manifest = {
        "schema": "TASK117_V12_STEP3_DEV40_EXECUTION_MANIFEST_V1",
        "status": "FROZEN_BEFORE_FIRST_STEP3_MODEL_CALL",
        "run_id": config["run_id"],
        "scope": "repeatedly observed Task86 DEV40 development data; not blind/external generalization",
        "model": model_identity,
        "init_identity_status": "INIT_IDENTITY_UNPROVEN",
        "task86_manifest_sha256": source_manifest_sha,
        "task86_harness_sha256": config["task86"]["harness_sha256"],
        "evaluator_core_sha256": config["task86"]["evaluator_core_sha256"],
        "termigen_adapter_sha256": config["task86"]["termigen_adapter_sha256"],
        "preflight_helper_sha256": config["task86"]["preflight_helper_sha256"],
        "evaluation": dict(config["evaluation"]),
        "task86_frozen_evaluation": source_manifest["evaluation"],
        "gpu_runtime_qualification": qualification_proof,
        "entries": entries,
    }
    return {
        "harness": harness,
        "core": core,
        "runtime": runtime,
        "adapter_path": str(Path(adapter.__file__).resolve()),
        "split": split,
        "old_eval": old_eval,
        "rows": rows,
        "entries": entries,
        "execution_manifest": execution_manifest,
        "model": model_identity,
        "tokenizer": tokenizer_result,
        "environments": environment_result,
        "gpu_runtime_qualification": qualification_proof,
    }


def _write_new_json(path: Path, value: Any) -> str:
    raw = _json_bytes(value)
    fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
    try:
        with os.fdopen(fd, "wb", closefd=False) as handle:
            handle.write(raw)
            handle.flush()
            os.fsync(handle.fileno())
    finally:
        os.close(fd)
    dir_fd = os.open(path.parent, os.O_RDONLY)
    try:
        os.fsync(dir_fd)
    finally:
        os.close(dir_fd)
    return hashlib.sha256(raw).hexdigest()


def _private_runtime_paths(root: Path) -> dict[str, Path]:
    return {
        "tmp": root / "runtime" / "tmp",
        "ray": root / "runtime" / "ray",
        "apptainer_cache": root / "runtime" / "apptainer_cache",
        "apptainer_tmp": root / "runtime" / "apptainer_tmp",
        "cuda_cache": root / "runtime" / "cuda_cache",
        "xdg_cache": root / "runtime" / "xdg_cache",
    }


def _prepare_private_runtime(root: Path) -> dict[str, str]:
    paths = _private_runtime_paths(root)
    for path in paths.values():
        path.mkdir(mode=0o700, parents=True, exist_ok=False)
        os.chmod(path, 0o700)
    return {name: str(path) for name, path in paths.items()}


def _build_core_binding_plan(
    config: dict[str, Any],
    stack: dict[str, Any],
    *,
    manifest_sha: str,
    runner_sha: str,
    gpu_snapshot: dict[str, Any],
) -> dict[str, Any]:
    """Resolve and validate every deterministic Core binding without mutation."""
    core = stack["core"]
    harness = stack["harness"]
    root = Path(config["run_root"])
    run_dir = root / "run"
    status_dir = root / "status"
    try:
        parquet_path = Path(harness.N20_TRAIN_PARQUET).resolve(strict=True)
        core_parquet_path = Path(core.TRAIN_PARQUET).resolve(strict=True)
        expected_parquet_sha = harness.EXPECTED_TRAIN_PARQUET_SHA256
        core_expected_parquet_sha = core.EXPECTED_PARQUET_SHA256
    except (AttributeError, KeyError, OSError, TypeError) as exc:
        raise EvalGateError(f"pinned Core/Task86 Parquet binding is incomplete: {type(exc).__name__}: {exc}") from exc
    if core_parquet_path != parquet_path:
        raise EvalGateError("pinned Core training Parquet path differs from the Task86 harness source")
    if core_expected_parquet_sha != expected_parquet_sha:
        raise EvalGateError("pinned Core training Parquet digest differs from the Task86 harness source")
    if len(expected_parquet_sha) != 64 or any(char not in "0123456789abcdef" for char in expected_parquet_sha):
        raise EvalGateError("Task86 harness training Parquet digest is not a lowercase SHA256")

    qualification_proof = stack.get("gpu_runtime_qualification")
    gpu_device_binding = _resolve_vllm_device_visibility(
        config, gpu_snapshot, runtime_qualification=qualification_proof
    )

    runtime = dict(stack["runtime"])
    if runtime.get("python_version") != "3.12.14":
        raise EvalGateError(f"unexpected pinned runtime Python version: {runtime.get('python_version')}")
    runtime.update({
        "model_path": str(config["model"]["path"]),
        "runtime_dtype": "bfloat16",
        "tensor_parallel_size": 4,
        "gpu_uuids": list(config["resources"]["gpu_uuids"]),
        "cuda_visible_devices_pinned": True,
        "cuda_visible_devices": gpu_device_binding["cuda_visible_devices"],
        "gpu_device_binding": gpu_device_binding,
    })
    env_paths = {name: str(path) for name, path in _private_runtime_paths(root).items()}
    core_values = {
        "ROOT": root,
        "MODEL": Path(config["model"]["path"]),
        "BASE_MODEL": Path(config["model"]["path"]),
        "RUN_DIR": run_dir,
        "PREFLIGHT_PATH": status_dir / "PREFLIGHT.json",
        "CONDITION": "TASK117_V12_STEP3_GLOBAL_STEP_3",
        "SUMMARY_STATUS": "TASK117_V12_STEP3_DEV40_EVAL_COMPLETE",
        "EVALUATION_SCOPE": "TASK86_REPEATEDLY_OBSERVED_DEV40_NOT_BLIND_OR_EXTERNAL_GENERALIZATION",
        "PARENT_TRAINING_UPDATES": 3,
        "CHECKPOINT_TREE_SHA256": stack["model"]["file_inventory_sha256"],
        "PARENT_TRAINING_EVIDENCE": {
            "training_run_id": "task117-rebuild-c-v12-seed17-five-updates",
            "checkpoint": "global_step_3",
            "export_manifest_sha256": stack["model"]["export_manifest_sha256"],
            "init_identity_status": "INIT_IDENTITY_UNPROVEN",
            "evaluation_optimizer_updates": 0,
        },
        "EXPECTED_MANIFEST_SHA256": manifest_sha,
        # This is the pinned N20 training Parquet identity, not the Task86 eval manifest.
        "EXPECTED_PARQUET_SHA256": expected_parquet_sha,
        "EXPECTED_MODEL_CONFIG_SHA256": stack["model"]["config_sha256"],
        "DISK_GUARD_BYTES": config["resources"]["disk_guard_bytes"],
        "VLLM_HF_OVERRIDES": {},
        "MAX_INPUT_TOKENS": config["evaluation"]["max_input_tokens"],
        "MAX_GENERATE_TOKENS_PER_TURN": config["evaluation"]["max_generate_tokens_per_turn"],
        "MAX_TURNS": config["evaluation"]["max_turns"],
        "MAX_OUTPUT_CHARS": config["evaluation"]["max_environment_output_chars"],
        "MODEL_CALL_CEILING": config["evaluation"]["max_model_calls"],
        "EVALUATION_RUNTIME_EVIDENCE": {
            "runner_sha256": runner_sha,
            "execution_manifest_sha256": manifest_sha,
            "task86_manifest_sha256": config["task86"]["paired_manifest_sha256"],
            "task86_harness_sha256": config["task86"]["harness_sha256"],
            "evaluator_core_sha256": config["task86"]["evaluator_core_sha256"],
            "termigen_adapter_sha256": config["task86"]["termigen_adapter_sha256"],
            "preflight_helper_sha256": config["task86"]["preflight_helper_sha256"],
            "claim_sha256": None,
            "fresh_resource_snapshot_sha256": None,
            "runtime": runtime,
            "private_runtime_paths": env_paths,
        },
    }
    environment = {
        "CUDA_VISIBLE_DEVICES": gpu_device_binding["cuda_visible_devices"],
        "HF_HUB_OFFLINE": "1",
        "TRANSFORMERS_OFFLINE": "1",
        "HF_DATASETS_OFFLINE": "1",
        "TMPDIR": env_paths["tmp"],
        "TMP": env_paths["tmp"],
        "TEMP": env_paths["tmp"],
        "RAY_TMPDIR": env_paths["ray"],
        "APPTAINER_CACHEDIR": env_paths["apptainer_cache"],
        "APPTAINER_TMPDIR": env_paths["apptainer_tmp"],
        "CUDA_CACHE_PATH": env_paths["cuda_cache"],
        "XDG_CACHE_HOME": env_paths["xdg_cache"],
    }
    binding_names = set(core_values)
    missing = sorted(name for name in CORE_REQUIRED_EXISTING_ATTRS if not hasattr(core, name))
    unexpected_dynamic = sorted(
        name for name in binding_names
        if not hasattr(core, name) and name not in CORE_ALLOWED_DYNAMIC_ATTRS
    )
    if missing or unexpected_dynamic:
        raise EvalGateError(
            "pinned Core binding surface mismatch: "
            f"missing_existing={missing}, unexpected_dynamic={unexpected_dynamic}"
        )
    run_base = getattr(core, "run_base", None)
    if not callable(run_base):
        raise EvalGateError("pinned Core run_base is missing or not callable")
    try:
        inspect.signature(run_base).bind({}, [], {}, {})
    except (TypeError, ValueError) as exc:
        raise EvalGateError(f"pinned Core run_base call contract is incompatible: {exc}") from exc
    heldout_ids = stack["split"]["heldout_eval_task_ids"]
    rows_by_task = stack["rows"]
    missing_heldout = sorted(set(heldout_ids) - set(rows_by_task))
    if missing_heldout:
        raise EvalGateError(f"pinned Core launch rows are missing held-out task IDs: {missing_heldout}")
    return {
        "schema": "STEP3_DEV40_CORE_BINDING_PLAN_V1",
        "core_values": core_values,
        "environment": environment,
        "runtime": runtime,
        "gpu_device_binding": gpu_device_binding,
        "gpu_runtime_qualification": qualification_proof,
        "private_runtime_paths": env_paths,
        "parquet_binding": {
            "path": str(parquet_path),
            "sha256": expected_parquet_sha,
            "source": "pinned Task86 harness EXPECTED_TRAIN_PARQUET_SHA256",
            "core_path_matches": True,
            "core_digest_matches": True,
        },
    }


def _configure_core(stack: dict[str, Any], binding_plan: dict[str, Any], *, claim_sha: str, resources: dict[str, Any]) -> dict[str, Any]:
    """Apply a prevalidated binding plan after the one-shot Claim boundary."""
    core = stack["core"]
    core_values = dict(binding_plan["core_values"])
    runtime_evidence = dict(core_values["EVALUATION_RUNTIME_EVIDENCE"])
    runtime_evidence["claim_sha256"] = claim_sha
    runtime_evidence["fresh_resource_snapshot_sha256"] = canonical_sha(resources)
    core_values["EVALUATION_RUNTIME_EVIDENCE"] = runtime_evidence
    for name, value in core_values.items():
        setattr(core, name, value)
    os.environ.update(binding_plan["environment"])
    return binding_plan["runtime"]


def _build_preclaim_documents(
    config: dict[str, Any],
    git_identity: dict[str, str],
    stack: dict[str, Any],
    binding_plan: dict[str, Any],
    *,
    config_sha: str,
    runner_sha: str,
    resources: dict[str, Any],
    created_unix: float,
) -> tuple[dict[str, Any], str, dict[str, Any], dict[str, Any]]:
    execution_manifest = _json_normalized(stack["execution_manifest"], label="EXECUTION_MANIFEST")
    if not isinstance(execution_manifest, dict):
        raise EvalGateError("EXECUTION_MANIFEST must be a JSON object")
    manifest_sha = hashlib.sha256(_json_bytes(execution_manifest)).hexdigest()
    binding_plan_sha = _binding_plan_sha(binding_plan)
    plan: dict[str, Any] = {
        "schema": "TASK117_V12_STEP3_DEV40_PLAN_V1",
        "status": "DEV40_PRECLAIM_PASS",
        "run_id": config["run_id"],
        "execution_commit": git_identity["commit"],
        "runner_sha256": runner_sha,
        "config_sha256": config_sha,
        "model": stack["model"],
        "execution_manifest_sha256": manifest_sha,
        "core_binding_plan_sha256": binding_plan_sha,
        "core_parquet_binding": binding_plan["parquet_binding"],
        "gpu_device_binding": binding_plan["gpu_device_binding"],
        "gpu_runtime_qualification": binding_plan["gpu_runtime_qualification"],
        "task86_manifest_sha256": config["task86"]["paired_manifest_sha256"],
        "trajectory_target": 40,
        "maximum_model_calls": 320,
        "optimizer_updates": 0,
        "gpu_uuids": config["resources"]["gpu_uuids"],
        "no_retry_or_resume": True,
    }
    normalized_plan = _json_normalized(plan, label="RUN_PLAN")
    if not isinstance(normalized_plan, dict):
        raise EvalGateError("RUN_PLAN must be a JSON object")
    normalized_plan["plan_sha256"] = canonical_sha(normalized_plan)
    normalized_plan = _json_normalized(normalized_plan, label="RUN_PLAN")
    if not isinstance(normalized_plan, dict):
        raise EvalGateError("RUN_PLAN must remain a JSON object after normalization")
    preflight = {
        "status": "TASK117_V12_STEP3_DEV40_PRECLAIM_PASS",
        "condition": "TASK117_V12_STEP3_GLOBAL_STEP_3",
        "plan_sha256": normalized_plan["plan_sha256"],
        "execution_manifest_sha256": manifest_sha,
        "core_binding_plan_sha256": binding_plan_sha,
        "core_parquet_binding": binding_plan["parquet_binding"],
        "gpu_device_binding": binding_plan["gpu_device_binding"],
        "gpu_runtime_qualification": binding_plan["gpu_runtime_qualification"],
        "task86_manifest_sha256": config["task86"]["paired_manifest_sha256"],
        "model": stack["model"],
        "runtime": stack["runtime"],
        "resources": resources,
        "free_bytes": resources["disk_available_bytes"],
        "evaluator_script_sha256": runner_sha,
        "task86_harness_sha256": config["task86"]["harness_sha256"],
        "evaluator_core_sha256": config["task86"]["evaluator_core_sha256"],
        "termigen_adapter_sha256": config["task86"]["termigen_adapter_sha256"],
        "preflight_helper_sha256": config["task86"]["preflight_helper_sha256"],
        "checked_sif_count": stack["environments"]["checked_sifs"],
        "checked_source_tree_count": stack["environments"]["checked_source_trees"],
        "trajectory_target": 40,
        "model_calls": 0,
        "optimizer_updates": 0,
        "claim_created": False,
        "cuda_initialized": False,
        "created_unix": created_unix,
    }
    normalized_preflight = _json_normalized(preflight, label="PREFLIGHT")
    if not isinstance(normalized_preflight, dict):
        raise EvalGateError("PREFLIGHT must be a JSON object")
    stack["execution_manifest"] = execution_manifest
    return execution_manifest, manifest_sha, normalized_plan, normalized_preflight


def _cpu_check(config_path: Path, config: dict[str, Any], config_sha: str, expected_config_sha: str, expected_commit: str) -> int:
    if config_sha != expected_config_sha:
        raise EvalGateError("resolved config SHA256 differs from the supplied frozen digest")
    preexisting_vllm_modules = sorted(
        name for name in sys.modules
        if name == "vllm" or name.startswith("vllm.")
    )
    if preexisting_vllm_modules:
        raise EvalGateError(f"CPU-only gate requires a process without vLLM imports: {preexisting_vllm_modules[:8]}")
    expected_branch = config.get("execution", {}).get("branch", RUN_IDENTITIES[config["run_id"]]["branch"])
    git_identity = _git_identity(expected_commit, expected_branch)
    env_keys = (
        "CUDA_VISIBLE_DEVICES",
        "HF_HUB_OFFLINE",
        "TRANSFORMERS_OFFLINE",
        "HF_DATASETS_OFFLINE",
    )
    env_before = {key: os.environ.get(key) for key in env_keys}
    sys_path_before = list(sys.path)
    modules_before = set(sys.modules)
    payload: dict[str, Any]
    scratch: Path | None = None
    try:
        # The historical R2 root contains a consumed Claim. Never use it for
        # validation; all boundary artifacts below live in an ephemeral root.
        with tempfile.TemporaryDirectory(prefix="step3-dev40-cpu-boundary-") as temp_dir:
            scratch = Path(temp_dir)
            cpu_config = dict(config)
            cpu_config["run_root"] = str(scratch / "core-probe")
            root, claim, run_dir = validate_isolation(cpu_config)
            os.environ["CUDA_VISIBLE_DEVICES"] = ""
            os.environ["HF_HUB_OFFLINE"] = "1"
            os.environ["TRANSFORMERS_OFFLINE"] = "1"
            os.environ["HF_DATASETS_OFFLINE"] = "1"
            stack = _cpu_contract(cpu_config, full_preclaim=False)
            _check_no_cuda_initialized()
            runner_sha = sha256_file(HERE)
            # This is an explicitly synthetic resource snapshot for testing
            # JSON and Core guards. It is not represented as a live GPU check.
            probe_free_bytes = max(
                int(cpu_config["resources"]["disk_min_free_bytes"]),
                int(cpu_config["resources"]["disk_guard_bytes"]) + 1,
            )
            probe_resources = {
                "ram_available_bytes": int(cpu_config["resources"]["ram_min_bytes"]),
                "disk_available_bytes": probe_free_bytes,
                "disk_reservation_bytes": int(cpu_config["resources"]["disk_reservation_bytes"]),
                "disk_guard_bytes": int(cpu_config["resources"]["disk_guard_bytes"]),
                "gpu": {
                    "all_host_devices": {},
                    "selected_devices": [],
                    "selected_compute_processes": [],
                },
            }
            authorized_pairs = list(zip(
                cpu_config["resources"]["gpu_indices"],
                cpu_config["resources"]["gpu_uuids"],
                strict=True,
            ))
            authorized_by_index = dict(authorized_pairs)
            for index in range(8):
                probe_resources["gpu"]["all_host_devices"][str(index)] = {
                    "index": index,
                    "name": "RTX 4090 CPU fixture",
                    "uuid": authorized_by_index.get(index, f"CPU-FIXTURE-{index}"),
                    "memory_used_mib": 0,
                    "utilization_percent": 0,
                }
            probe_resources["gpu"]["selected_devices"] = [
                probe_resources["gpu"]["all_host_devices"][str(index)]
                for index, _uuid in authorized_pairs
            ]
            execution_manifest = _json_normalized(stack["execution_manifest"], label="EXECUTION_MANIFEST")
            if not isinstance(execution_manifest, dict):
                raise EvalGateError("CPU probe EXECUTION_MANIFEST must be an object")
            manifest_sha = hashlib.sha256(_json_bytes(execution_manifest)).hexdigest()
            binding_plan = _build_core_binding_plan(
                cpu_config,
                stack,
                manifest_sha=manifest_sha,
                runner_sha=runner_sha,
                gpu_snapshot=probe_resources["gpu"],
            )
            execution_manifest, manifest_sha, plan, preflight = _build_preclaim_documents(
                cpu_config,
                git_identity,
                stack,
                binding_plan,
                config_sha=config_sha,
                runner_sha=runner_sha,
                resources=probe_resources,
                created_unix=0.0,
            )
            stack["execution_manifest"] = execution_manifest
            stack["entries"] = execution_manifest["entries"]
            status_dir = root / "status"
            status_dir.mkdir(mode=0o700, parents=True, exist_ok=False)
            manifest_sha_written, manifest_readback = _write_new_json_verified(
                status_dir / "STEP3_DEV40_MANIFEST.json", execution_manifest, label="EXECUTION_MANIFEST"
            )
            if manifest_sha_written != manifest_sha:
                raise EvalGateError("CPU probe manifest digest changed on persistence")
            plan_sha_written, plan_readback = _write_new_json_verified(
                status_dir / "RUN_PLAN.json", plan, label="RUN_PLAN"
            )
            preflight_sha, preflight_readback = _write_new_json_verified(
                status_dir / "PREFLIGHT.json", preflight, label="PREFLIGHT"
            )
            if plan_readback != plan or preflight_readback != preflight:
                raise EvalGateError("CPU probe canonical document objects changed after readback")
            loaded_vllm_modules = sorted(
                name for name in sys.modules
                if name == "vllm" or name.startswith("vllm.")
            )
            if loaded_vllm_modules:
                raise EvalGateError(f"CPU-only gate imported vLLM: {loaded_vllm_modules[:8]}")
            core_guard = _probe_pinned_core_pure_prefix(
                stack,
                binding_plan,
                preflight_path=status_dir / "PREFLIGHT.json",
                run_dir=run_dir,
                preflight=preflight_readback,
            )
            _check_no_cuda_initialized()
            payload = {
                "status": "STEP3_DEV40_CPU_PREMODEL_GATE_PASS",
                "run_id": config["run_id"],
                "commit": git_identity["commit"],
                "config_sha256": config_sha,
                "runner_sha256": runner_sha,
                "model": {k: stack["model"].get(k) for k in ("path", "global_step", "init_identity_status", "weights_bytes", "export_manifest_sha256")},
                "manifest_sha256": config["task86"]["paired_manifest_sha256"],
                "slot_count": len(stack["entries"]),
                "tokenizer_check": stack["tokenizer"],
                "pinned_runtime": stack["runtime"],
                "core_binding_plan_sha256": _binding_plan_sha(binding_plan),
                "core_parquet_binding": binding_plan["parquet_binding"],
                "core_guard": core_guard,
                "serialization_roundtrip": {
                    "execution_manifest_sha256": manifest_sha_written,
                    "run_plan_sha256": plan_sha_written,
                    "preflight_sha256": preflight_sha,
                    "strict_readback_match": True,
                    "canonical_gpu_map_keys": "string",
                },
                "cuda_initialized": False,
                "model_loaded": False,
                "environment_instantiated": False,
                "run_base_pure_prefix_called": True,
                "run_base_evaluator_body_started": False,
                "vllm_imported": bool(loaded_vllm_modules),
                "claim_created": False,
                "production_run_root_touched": False,
                "ephemeral_probe_root_created": root.exists(),
                "claim_exists_during_check": claim.exists(),
                "run_dir_exists_during_check": run_dir.exists(),
            }
    finally:
        for key, value in env_before.items():
            if value is None:
                os.environ.pop(key, None)
            else:
                os.environ[key] = value
        sys.path[:] = sys_path_before
        for module_name in ("step3_pinned_task86_harness", "task86_pinned_n20_eval_core"):
            if module_name not in modules_before:
                sys.modules.pop(module_name, None)
    payload["scratch_root_removed"] = scratch is not None and not scratch.exists()
    payload["old_claim_or_output_touched"] = False
    print(json.dumps(payload, sort_keys=True), flush=True)
    return 0


def _run_once(config_path: Path, config: dict[str, Any], config_sha: str, expected_config_sha: str, expected_commit: str) -> int:
    if config_sha != expected_config_sha:
        raise EvalGateError("resolved config SHA256 differs from the supplied frozen digest")
    expected_branch = config.get("execution", {}).get("branch", RUN_IDENTITIES[config["run_id"]]["branch"])
    git_identity = _git_identity(expected_commit, expected_branch)
    qualification_proof = _verify_gpu_runtime_qualification(config)
    root, claim_path, run_dir = validate_isolation(config)
    resources_before = _resource_snapshot(config)
    device_binding_before = _resolve_vllm_device_visibility(
        config, resources_before["gpu"], runtime_qualification=qualification_proof
    )
    os.environ["CUDA_VISIBLE_DEVICES"] = device_binding_before["cuda_visible_devices"]
    os.environ["HF_HUB_OFFLINE"] = "1"
    os.environ["TRANSFORMERS_OFFLINE"] = "1"
    os.environ["HF_DATASETS_OFFLINE"] = "1"
    stack = _cpu_contract(
        config,
        full_preclaim=True,
        progress=True,
        qualification_proof=qualification_proof,
    )
    _check_no_cuda_initialized()
    resources = _resource_snapshot(config)
    device_binding = _resolve_vllm_device_visibility(
        config, resources["gpu"], runtime_qualification=qualification_proof
    )
    if device_binding != device_binding_before:
        raise EvalGateError("authorized host GPU index/UUID mapping changed during preclaim")
    os.environ["CUDA_VISIBLE_DEVICES"] = device_binding["cuda_visible_devices"]
    if resources["disk_available_bytes"] < resources_before["disk_available_bytes"] - 2 * GIB:
        raise EvalGateError("fresh disk availability dropped by more than 2 GiB during read-only preclaim")
    if root.exists() or root.is_symlink() or claim_path.exists() or run_dir.exists():
        raise EvalGateError("output/claim/run path appeared during preclaim; refusing to consume")

    runner_sha = sha256_file(HERE)
    execution_manifest = _json_normalized(stack["execution_manifest"], label="EXECUTION_MANIFEST")
    if not isinstance(execution_manifest, dict):
        raise EvalGateError("EXECUTION_MANIFEST must be a JSON object")
    manifest_sha = hashlib.sha256(_json_bytes(execution_manifest)).hexdigest()
    binding_plan = _build_core_binding_plan(
        config,
        stack,
        manifest_sha=manifest_sha,
        runner_sha=runner_sha,
        gpu_snapshot=resources["gpu"],
    )
    execution_manifest, manifest_sha, plan, preflight = _build_preclaim_documents(
        config,
        git_identity,
        stack,
        binding_plan,
        config_sha=config_sha,
        runner_sha=runner_sha,
        resources=resources,
        created_unix=time.time(),
    )
    stack["execution_manifest"] = execution_manifest
    stack["entries"] = execution_manifest["entries"]
    binding_plan_sha = _binding_plan_sha(binding_plan)

    root.mkdir(mode=0o700, parents=False, exist_ok=False)
    os.chmod(root, 0o700)
    status_dir = root / "status"
    status_dir.mkdir(mode=0o700)
    (root / "logs").mkdir(mode=0o700)
    stack["private_runtime"] = _prepare_private_runtime(root)
    plan_path = status_dir / "RUN_PLAN.json"
    preflight_path = status_dir / "PREFLIGHT.json"
    manifest_path = status_dir / "STEP3_DEV40_MANIFEST.json"
    manifest_sha_written, execution_manifest = _write_new_json_verified(
        manifest_path, execution_manifest, label="EXECUTION_MANIFEST"
    )
    if manifest_sha_written != manifest_sha:
        raise EvalGateError("persisted execution manifest SHA mismatch before Claim")
    _, plan = _write_new_json_verified(plan_path, plan, label="RUN_PLAN")
    preflight_sha, preflight = _write_new_json_verified(preflight_path, preflight, label="PREFLIGHT")
    core_guard = _probe_pinned_core_pure_prefix(
        stack,
        binding_plan,
        preflight_path=preflight_path,
        run_dir=run_dir,
        preflight=preflight,
    )
    premodel_guard_path = status_dir / "PREMODEL_GUARD.json"
    premodel_guard_sha, _ = _write_new_json_verified(
        premodel_guard_path, core_guard, label="PREMODEL_GUARD"
    )
    # Recheck selected resources immediately before the one-shot boundary.
    resources = _resource_snapshot(config)
    if resources["disk_available_bytes"] < config["resources"]["disk_min_free_bytes"]:
        raise EvalGateError("final disk reserve failed before Claim")
    final_device_binding = _resolve_vllm_device_visibility(
        config, resources["gpu"], runtime_qualification=qualification_proof
    )
    if final_device_binding != binding_plan["gpu_device_binding"]:
        raise EvalGateError("authorized host GPU index/UUID mapping changed before Claim")
    if root.exists() is False or claim_path.exists() or run_dir.exists():
        raise EvalGateError("new run paths changed before Claim")
    claim = {
        "schema": "TASK117_V12_STEP3_DEV40_CLAIM_V1",
        "status": "DEV40_CLAIM_CONSUMED_ONE_SHOT",
        "run_id": config["run_id"],
        "authorization_issue_comment_id": config["authorization"]["issue_comment_id"],
        "authorization_source": config["authorization"]["issue_url"],
        "execution_commit": git_identity["commit"],
        "branch": git_identity["branch"],
        "runner_sha256": runner_sha,
        "config_sha256": config_sha,
        "plan_sha256": plan["plan_sha256"],
        "preflight_sha256": preflight_sha,
        "premodel_guard_sha256": premodel_guard_sha,
        "execution_manifest_sha256": manifest_sha,
        "core_binding_plan_sha256": binding_plan_sha,
        "model": stack["model"],
        "task86_manifest_sha256": config["task86"]["paired_manifest_sha256"],
        "task86_harness_sha256": config["task86"]["harness_sha256"],
        "evaluator_core_sha256": config["task86"]["evaluator_core_sha256"],
        "termigen_adapter_sha256": config["task86"]["termigen_adapter_sha256"],
        "preflight_helper_sha256": config["task86"]["preflight_helper_sha256"],
        "gpu_uuids": config["resources"]["gpu_uuids"],
        "cuda_visible_devices": binding_plan["gpu_device_binding"]["cuda_visible_devices"],
        "gpu_device_binding": binding_plan["gpu_device_binding"],
        "gpu_runtime_qualification": qualification_proof,
        "fresh_resource_snapshot": resources,
        "trajectory_target": 40,
        "max_model_calls": 320,
        "optimizer_updates": 0,
        "no_retry_or_resume": True,
        "consumed_unix": time.time(),
    }
    claim_sha = _write_new_json(claim_path, claim)
    print(json.dumps({"event": "claim_consumed", "run_id": config["run_id"], "claim_sha256": claim_sha}, sort_keys=True), flush=True)

    core = stack["core"]
    try:
        _configure_core(stack, binding_plan, claim_sha=claim_sha, resources=resources)
        rows = stack["rows"]
        heldout_rows = {task: rows[task] for task in stack["split"]["heldout_eval_task_ids"]}
        core.run_base(execution_manifest, execution_manifest["entries"], heldout_rows, preflight)
        summary_path = run_dir / "summary.json"
        summary = _read_json(summary_path)
        if summary.get("status") != "TASK117_V12_STEP3_DEV40_EVAL_COMPLETE" or summary.get("completed_trajectories") != 40:
            raise EvalGateError("evaluator returned without the exact 40-slot completion receipt")
        results_path = run_dir / "trajectories.jsonl"
        results = _read_completed_trajectory_rows(results_path, strict=True)
        keys = [(row.get("task_id"), int(row.get("eval_seed", -1)), int(row.get("eval_slot", -1))) for row in results]
        expected_keys = [(entry["task_id"], int(entry["eval_seed"]), int(entry["eval_slot"])) for entry in execution_manifest["entries"]]
        if keys != expected_keys or len(set(keys)) != 40:
            raise EvalGateError("canonical trajectory file does not contain the exact ordered 40 unique slots")
        print(json.dumps({"status": "DEV40_EVAL_COMPLETE", "success_count": summary["success_count"], "target": 40, "success_rate": summary["success_rate"], "claim_sha256": claim_sha, "run_dir": str(run_dir)}, sort_keys=True), flush=True)
        return 0
    except BaseException as exc:
        completed = 0
        trajectory_path = run_dir / "trajectories.jsonl"
        if trajectory_path.is_file():
            try:
                completed = _completed_trajectory_count(trajectory_path)
            except Exception:
                pass
        failure_path = status_dir / "FAILURE.json"
        if not failure_path.exists():
            _write_new_json(failure_path, {
                "status": "DEV40_FAILED_CLAIM_CONSUMED_NO_RETRY",
                "error_type": type(exc).__name__,
                "error": str(exc),
                "traceback": traceback.format_exc(),
                "completed_trajectories": completed,
                "claim_sha256": claim_sha,
                "failed_unix": time.time(),
            })
        raise


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--config", type=Path, required=True)
    parser.add_argument("--expected-config-sha256", required=True)
    parser.add_argument("--expected-commit", required=True)
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("--cpu-check", action="store_true")
    mode.add_argument("--run-once", action="store_true")
    args = parser.parse_args()
    config_path = args.config.resolve(strict=True)
    config_sha = sha256_file(config_path)
    config = _read_json(config_path)
    validate_config(config)
    try:
        if args.cpu_check:
            return _cpu_check(config_path, config, config_sha, args.expected_config_sha256, args.expected_commit)
        return _run_once(config_path, config, config_sha, args.expected_config_sha256, args.expected_commit)
    except Exception as exc:
        if args.cpu_check:
            status = "DEV40_CPU_LAUNCH_BOUNDARY_BLOCKED"
        else:
            claim_path = Path(config["run_root"]) / "status" / "DEV40_CLAIM.json"
            status = "DEV40_FAILED_CLAIM_CONSUMED_NO_RETRY" if claim_path.is_file() else "DEV40_PRECLAIM_NO_GO"
        print(json.dumps({"status": status, "error_type": type(exc).__name__, "error": str(exc)}, sort_keys=True), file=sys.stderr, flush=True)
        raise


if __name__ == "__main__":
    raise SystemExit(main())
