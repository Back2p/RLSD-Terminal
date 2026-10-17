#!/usr/bin/env python3
"""Task86 one-pass paired M0/M2 evaluation, using the frozen N20 evaluator core.

This adapter freezes the Task86 10-task x 2-seed x 2-slot grid, binds each
condition to its exact merged-model tree, and invokes the already-used N20
inference loop without changing its decoding or verifier behavior.  It never
trains, scores policy loss, exports weights, or retries a consumed claim.
"""

from __future__ import annotations

import argparse
import hashlib
import importlib.util
import json
import os
import shutil
import subprocess
import sys
import time
from pathlib import Path
from typing import Any


HERE = Path(__file__).resolve().parent
RECOVERY_DIR = HERE / "recovery03"
if str(RECOVERY_DIR) not in sys.path:
    sys.path.insert(0, str(RECOVERY_DIR))

import task86_grpo_preflight as task86_pf  # noqa: E402


TASK86_ROOT = Path("/mnt/data/ywj/task86_sft_grpo_20261018")
SPLIT_PATH = TASK86_ROOT / "manifests/task86_split_eval_manifest.json"
TASK86_EVAL_MANIFEST_PATH = TASK86_ROOT / "manifests/task86_m0_m2_eval_manifest_v1.json"
N20_ROOT = Path(
    "/mnt/data/ywj/formal_v23_monday_n36_pilot_20260926/recovery/post_incident_n20_20260927/training/seed17_n20_controlled_20260927"
)
N20_EVAL_MANIFEST = N20_ROOT / "manifests/n20_report_eval_manifest.json"
N20_TRAIN_PARQUET = N20_ROOT / "data/train20_seed17.parquet"
N20_EXEC_ROOT = N20_ROOT / "runtime/n20_exec"
N20_EVAL_CORE = N20_EXEC_ROOT / "n20_hindsight_rlsd_final_checkpoint_eval_20260928.py"
EXPECTED_SPLIT_SHA256 = "b529ca5322cff1e7c7dfebf78075ab2a04cb4cc6e5efb953e5a7ec736d8a9b7e"
EXPECTED_N20_EVAL_MANIFEST_SHA256 = "c533f7fc3df832e96ae40bad1c5e66f7ba5d9c2216cfc4c0edd3d5d1dc0a1864"
EXPECTED_TRAIN_PARQUET_SHA256 = "bc060010aeefc86fb64609bcfaf927e63bffa7558fb3ce7dd6f6c5fb908161ff"
EXPECTED_N20_EVAL_CORE_SHA256 = "bc0c990c4da9c7eeb97e2ebcbacba3760f8555180281b4ab3cb47764ad9bb272"
EXPECTED_N20_EXECUTION_MANIFEST_SHA256 = "c5d9770377fd320c9771a415905ae19ed49820a8f8b6d3f07c1c1d37df5bf3c4"
EXPECTED_COMMON_N20_MANIFEST_PATH = N20_ROOT.parent.parent / "n20_common_survivor_manifest.json"
EXPECTED_COMMON_N20_MANIFEST_SHA256 = "6ee7adfd02f1a1342d1ce14cab406a3dae7491e2ac861c5123b5df1addf19fea"
EXPECTED_COMMON_N20_MANIFEST_CANONICAL_SHA256 = "0124b2a6b58fd874c5e053bd7f45daee86ce999145f4e2ce51904a2c1ae9e53f"
M2_MERGE_RECEIPT = TASK86_ROOT / "status/TASK86_M2_RECOVERY03_MERGE_RECEIPT.json"
EXPECTED_M2_MERGE_RECEIPT_SHA256 = "1d1a28292a736f9fde768de9128af2d6a0cfee236e9aa68033353c7376270e00"

STATUS_ROOT = TASK86_ROOT / "status/task86_m0_m2_eval_v1"
RUNS_ROOT = TASK86_ROOT / "runs/task86_m0_m2_eval_v1"
PROBE_ROOT = TASK86_ROOT / "eval_m0_m2_v1_model_free_probe"
DISK_RESERVATION_BYTES = 128 * 1024**3
RAM_MIN_BYTES = 128 * 1024**3
TASK86_EVAL_DISK_GUARD_BYTES = 64 * 1024**3
MAX_INPUT_TOKENS = 36_608
MAX_GENERATE_TOKENS_PER_TURN = 4_096
MAX_TURNS = 8
MAX_OUTPUT_CHARS = 20_000
MODEL_CALL_CEILING_PER_CONDITION = 40 * MAX_TURNS
EXPECTED_GPU_UUIDS = (
    "GPU-76a1c4d1-4f62-4d52-081d-0d3406025924",
    "GPU-acf45575-d38e-c4f6-eff6-6eb5639971d7",
    "GPU-a5a1b54a-771d-5aaf-b0da-4d0d660d9c39",
    "GPU-73ef710e-5c90-9bda-cd02-40f0295154ec",
    "GPU-c864a3c2-62de-9294-0351-07ac36735d4f",
    "GPU-218deb0f-9e30-8fd0-a9e3-dd04e1962d7a",
    "GPU-dcc8a9a9-80db-18d6-12fe-535337516dc7",
    "GPU-5445fba8-bd1c-f11f-889b-280f85e7859c",
)
EXPECTED_MODELS = {
    "M0": {
        "path": Path("/mnt/data/ywj/task83_sft_cpu_audit_20261017/cpu_impl/status/sft_candidate1_qwen3_8b_merged_seed17"),
        "tree_sha256": "54d03d8193142a59c7ca05cc15cf504d64bd64d52583ebb340871bb4675e43db",
        "config_sha256": "f7c4eadfbbf522470667b797a3c89be2524832d2d599797248dc304fff447c30",
        "parent_task86_updates": 0,
        "parent_training_evidence": "Task83 frozen merged-SFT initialization; zero Task86 incremental updates",
    },
    "M2": {
        "path": TASK86_ROOT / "models/m2_terminal_sft_recovery03",
        "tree_sha256": "2e27af6f7052456061d120b645ce739d69bbc70b14e247fc8cdcae9efd1d11a6",
        "config_sha256": "434a5e1130330ca50d8f5bf89619f0931895b19039add18aa4f612bc6e596ca4",
        "parent_task86_updates": 17,
        "parent_training_evidence": "Task86 SFT Recovery-03 receipt 1d1a28292a736f9fde768de9128af2d6a0cfee236e9aa68033353c7376270e00",
    },
}


class EvalError(RuntimeError):
    pass


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for chunk in iter(lambda: stream.read(4 * 1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def canonical_sha(value: Any) -> str:
    raw = json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=False).encode("utf-8")
    return hashlib.sha256(raw).hexdigest()


def verify_n20_manifest_binding(
    execution_manifest: dict[str, Any],
    common_manifest: dict[str, Any],
    *,
    common_manifest_path: str,
    common_manifest_file_sha256: str,
    split_canonical_sha256: str,
) -> str:
    """Verify the execution manifest's binding to the separate frozen N20 manifest."""
    common_path = Path(common_manifest_path)
    if common_path != EXPECTED_COMMON_N20_MANIFEST_PATH:
        raise EvalError("execution manifest points at an unexpected N20 common-survivor manifest")
    if common_manifest_file_sha256 != EXPECTED_COMMON_N20_MANIFEST_SHA256:
        raise EvalError("N20 common-survivor manifest file SHA256 mismatch")
    canonical_body = {
        key: value for key, value in common_manifest.items()
        if key != "canonical_manifest_sha256"
    }
    actual_canonical = canonical_sha(canonical_body)
    if actual_canonical != EXPECTED_COMMON_N20_MANIFEST_CANONICAL_SHA256:
        raise EvalError("N20 common-survivor manifest canonical SHA256 mismatch")
    if common_manifest.get("canonical_manifest_sha256") != actual_canonical:
        raise EvalError("N20 common-survivor manifest self-digest field mismatch")
    if execution_manifest.get("frozen_n20_manifest_path") != str(common_path):
        raise EvalError("N20 execution manifest path binding mismatch")
    if execution_manifest.get("frozen_n20_manifest_sha256") != common_manifest_file_sha256:
        raise EvalError("N20 execution manifest file-hash binding mismatch")
    if execution_manifest.get("frozen_n20_manifest_canonical_sha256") != actual_canonical:
        raise EvalError("N20 execution manifest canonical-hash binding mismatch")
    if split_canonical_sha256 != actual_canonical:
        raise EvalError("Task86 split canonical N20 manifest binding mismatch")
    return actual_canonical


def write_exclusive_json(path: Path, payload: dict[str, Any]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    raw = (json.dumps(payload, sort_keys=True, indent=2, ensure_ascii=False) + "\n").encode("utf-8")
    fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
    try:
        with os.fdopen(fd, "wb", closefd=False) as stream:
            stream.write(raw)
            stream.flush()
            os.fsync(stream.fileno())
    finally:
        os.close(fd)
    dir_fd = os.open(path.parent, os.O_RDONLY)
    try:
        os.fsync(dir_fd)
    finally:
        os.close(dir_fd)


def _import_eval_core():
    if sha256_file(N20_EVAL_CORE) != EXPECTED_N20_EVAL_CORE_SHA256:
        raise EvalError("pinned N20 evaluator core SHA256 changed")
    spec = importlib.util.spec_from_file_location("task86_pinned_n20_eval_core", N20_EVAL_CORE)
    if spec is None or spec.loader is None:
        raise EvalError("cannot import the pinned N20 evaluation core")
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module
    spec.loader.exec_module(module)
    return module


def _tree_identity(condition: str, root: Path) -> tuple[list[dict[str, Any]], int, str]:
    try:
        if condition == "M0":
            # M0's immutable Task83 export receipt uses the JSON-row digest.
            return task86_pf.receipt_tree_inventory(root)
        if condition == "M2":
            # M2's Task86 merge receipt uses the newline/path/size/SHA digest.
            return task86_pf.task86_merged_tree_inventory(root)
        raise EvalError(f"unknown Task86 model condition: {condition}")
    except Exception as exc:
        raise EvalError(f"cannot verify model tree {root}: {exc}") from exc


def verify_m2_merge_receipt(
    receipt: dict[str, Any],
    *,
    model_root: Path,
    model_rows: list[dict[str, Any]],
    model_tree_sha256: str,
) -> None:
    """Bind M2 to its merge receipt without confusing SFT config with model config."""
    if receipt.get("status") != "TASK86_M2_RECOVERY03_MERGE_COMPLETE":
        raise EvalError("M2 merge receipt status is not complete")
    if Path(receipt.get("merged_model_root", "")) != model_root:
        raise EvalError("M2 merge receipt points at a different model root")
    if receipt.get("merged_tree_inventory_sha256") != model_tree_sha256:
        raise EvalError("M2 merge receipt tree binding differs from the live model")
    if receipt.get("merged_files") != model_rows:
        raise EvalError("M2 merge receipt file inventory differs from the live model")
    if receipt.get("base_model_tree_sha256") != EXPECTED_MODELS["M0"]["tree_sha256"]:
        raise EvalError("M2 merge receipt does not bind the frozen M0 source tree")
    if receipt.get("m2_tree_differs_from_m0_bytes") is not True:
        raise EvalError("M2 merge receipt does not attest a changed SFT model")


def _verify_model(condition: str) -> dict[str, Any]:
    expected = EXPECTED_MODELS[condition]
    root = expected["path"]
    if not root.is_dir() or root.is_symlink() or root.resolve(strict=True) != root:
        raise EvalError(f"model path is absent, indirect, or not a real directory: {root}")
    rows, total_bytes, tree_sha = _tree_identity(condition, root)
    config_sha = sha256_file(root / "config.json")
    if tree_sha != expected["tree_sha256"] or config_sha != expected["config_sha256"]:
        raise EvalError(f"{condition} model tree/config identity mismatch")
    config = json.loads((root / "config.json").read_text(encoding="utf-8"))
    if config.get("model_type") != "qwen3":
        raise EvalError(f"{condition} frozen model is not Qwen3")
    if len(rows) != 14:
        raise EvalError(f"{condition} model inventory is not the expected 14 files")
    merge_receipt_sha = None
    if condition == "M2":
        if sha256_file(M2_MERGE_RECEIPT) != EXPECTED_M2_MERGE_RECEIPT_SHA256:
            raise EvalError("M2 merge receipt SHA256 mismatch")
        receipt = json.loads(M2_MERGE_RECEIPT.read_text(encoding="utf-8"))
        verify_m2_merge_receipt(
            receipt,
            model_root=root,
            model_rows=rows,
            model_tree_sha256=tree_sha,
        )
        merge_receipt_sha = EXPECTED_M2_MERGE_RECEIPT_SHA256
    return {
        "condition": condition,
        "path": str(root),
        "tree_sha256": tree_sha,
        "config_sha256": config_sha,
        "model_type": config["model_type"],
        "files": len(rows),
        "bytes": total_bytes,
        "parent_task86_updates": expected["parent_task86_updates"],
        "parent_training_evidence": expected["parent_training_evidence"],
        "merge_receipt_sha256": merge_receipt_sha,
    }


def _load_rows_and_manifests() -> tuple[dict[str, Any], dict[str, Any], dict[str, dict[str, Any]], dict[str, Any]]:
    for path, expected, label in (
        (SPLIT_PATH, EXPECTED_SPLIT_SHA256, "Task86 split manifest"),
        (N20_EVAL_MANIFEST, EXPECTED_N20_EVAL_MANIFEST_SHA256, "frozen N20 eval manifest"),
        (N20_TRAIN_PARQUET, EXPECTED_TRAIN_PARQUET_SHA256, "frozen N20 train Parquet"),
    ):
        if sha256_file(path) != expected:
            raise EvalError(f"{label} SHA256 mismatch: {path}")
    split = json.loads(SPLIT_PATH.read_text(encoding="utf-8"))
    source = split.get("source", {})
    n20_execution = Path(source.get("n20_manifest_path", ""))
    if source.get("n20_manifest_file_sha256") != EXPECTED_N20_EXECUTION_MANIFEST_SHA256:
        raise EvalError("Task86 split execution-manifest file SHA binding mismatch")
    if sha256_file(n20_execution) != EXPECTED_N20_EXECUTION_MANIFEST_SHA256:
        raise EvalError("source N20 execution manifest SHA256 mismatch")
    n20_exec_obj = json.loads(n20_execution.read_text(encoding="utf-8"))
    common_n20_path = Path(n20_exec_obj.get("frozen_n20_manifest_path", ""))
    if common_n20_path != EXPECTED_COMMON_N20_MANIFEST_PATH:
        raise EvalError("N20 execution manifest points at an unexpected common-survivor manifest")
    common_n20_sha = sha256_file(common_n20_path)
    common_n20_obj = json.loads(common_n20_path.read_text(encoding="utf-8"))
    verify_n20_manifest_binding(
        n20_exec_obj,
        common_n20_obj,
        common_manifest_path=str(common_n20_path),
        common_manifest_file_sha256=common_n20_sha,
        split_canonical_sha256=str(source.get("n20_manifest_canonical_sha256", "")),
    )
    if source.get("training_parquet_path") != str(N20_TRAIN_PARQUET) or source.get("training_parquet_sha256") != EXPECTED_TRAIN_PARQUET_SHA256:
        raise EvalError("Task86 split points at a different source training Parquet")
    if split.get("split_rule", {}).get("frozen_before_success_trajectory_audit") is not True:
        raise EvalError("Task86 split was not frozen before success-trajectory audit")
    heldout = list(split.get("heldout_eval_task_ids", []))
    train_ids = list(split.get("train_task_ids", []))
    if len(heldout) != 10 or len(set(heldout)) != 10 or len(train_ids) != 10 or len(set(train_ids)) != 10:
        raise EvalError("Task86 split must contain 10 unique train and 10 unique heldout IDs")
    if set(heldout) & set(train_ids):
        raise EvalError("Task86 train/heldout task IDs overlap")
    entries = list(split.get("eval_rollout_manifest", []))
    validate_task86_schedule(heldout, entries)

    old_eval = json.loads(N20_EVAL_MANIFEST.read_text(encoding="utf-8"))
    old_entries = old_eval.get("entries", [])
    by_task: dict[str, list[dict[str, Any]]] = {}
    for entry in old_entries:
        by_task.setdefault(str(entry.get("task_id", "")), []).append(entry)
    if len(old_entries) != 40 or any(len(by_task.get(task, [])) != 2 for task in heldout):
        raise EvalError("frozen N20 evaluation manifest lacks exactly two source identities per heldout task")

    import pyarrow.parquet as pq

    raw_rows = pq.read_table(N20_TRAIN_PARQUET).to_pylist()
    row_by_task: dict[str, dict[str, Any]] = {}
    for row in raw_rows:
        info = row.get("extra_info") or {}
        task_id = str(info.get("task_id", ""))
        if not task_id or task_id in row_by_task:
            raise EvalError("source Parquet contains missing or duplicate task IDs")
        row_by_task[task_id] = row
    if len(row_by_task) != 20 or set(row_by_task) != set(heldout) | set(train_ids):
        raise EvalError("source Parquet task IDs do not exactly equal the frozen Task86 split")
    return split, old_eval, row_by_task, {task: values for task, values in by_task.items()}


def validate_task86_schedule(heldout: list[str], entries: list[dict[str, Any]]) -> None:
    if len(heldout) != 10 or len(set(heldout)) != 10:
        raise EvalError("Task86 heldout schedule must contain 10 unique task IDs")
    if len(entries) != 40 or [int(row.get("order", -1)) for row in entries] != list(range(40)):
        raise EvalError("Task86 frozen evaluation schedule must have exact orders 0..39")
    observed = [(row.get("task_id"), int(row.get("seed", -1)), int(row.get("slot", -1))) for row in entries]
    expected_grid = {(task, seed, slot) for task in heldout for seed in (311, 313) for slot in (0, 1)}
    if len(set(observed)) != 40 or set(observed) != expected_grid:
        raise EvalError("Task86 schedule is not the complete unique 10 x 2-seed x 2-slot grid")
    expected_order = [
        (task, seed, slot)
        for task in heldout
        for seed, slot in ((311, 0), (311, 1), (313, 0), (313, 1))
    ]
    if observed != expected_order:
        raise EvalError("Task86 schedule order differs from its frozen task/seed/slot ordering")


def task86_runtime_order(entry: dict[str, Any]) -> dict[str, Any]:
    """Adapt one frozen row to run_base's legacy field names without changing its pair key."""
    result = dict(entry)
    result["eval_seed"] = int(entry["seed"])
    result["eval_slot"] = int(entry["slot"])
    # The pinned evaluator forms runtime paths from task order + slot, but its
    # old order was only unique for a 20x2 grid. Use the frozen Task86 global
    # order to keep 10x2-seedx2-slot runtime paths unique; task/seed/slot is
    # still the canonical comparison key.
    result["n20_task_order"] = int(entry["order"])
    return result


def _build_eval_manifest(
    split: dict[str, Any],
    old_eval: dict[str, Any],
    rows: dict[str, dict[str, Any]],
    old_entries_by_task: dict[str, list[dict[str, Any]]],
    model_identities: dict[str, dict[str, Any]],
) -> dict[str, Any]:
    core_sampling = old_eval.get("evaluation", {})
    expected_sampling = {
        "temperature": 0,
        "top_p": 1,
        "top_k": -1,
        "min_p": 0,
        "stop": ["</command>", "</action>"],
        "include_stop_str_in_output": True,
    }
    if core_sampling.get("generation_sampling") != expected_sampling:
        raise EvalError("frozen N20 decode parameters do not match the Task86 comparison contract")
    if (core_sampling.get("horizon_turns"), core_sampling.get("max_input_tokens"), core_sampling.get("max_generate_tokens_per_turn"), core_sampling.get("environment", {}).get("max_output_length")) != (MAX_TURNS, MAX_INPUT_TOKENS, MAX_GENERATE_TOKENS_PER_TURN, MAX_OUTPUT_CHARS):
        raise EvalError("frozen N20 H8/context/generation/output limits differ from Task86 evaluation")

    enriched = []
    for row in split["eval_rollout_manifest"]:
        task_id = row["task_id"]
        source_entries = old_entries_by_task[task_id]
        first = source_entries[0]
        if any(
            any(candidate.get(key) != first.get(key) for key in ("primary_family", "source_tree_sha256", "sif_path", "sif_sha256", "sif_bytes", "student_prompt_sha256", "source_path", "verifier_timeout_sec"))
            for candidate in source_entries[1:]
        ):
            raise EvalError(f"source environment identity differs across the two N20 slots: {task_id}")
        enriched.append({
            **task86_runtime_order(row),
            "task_id": task_id,
            "primary_family": first["primary_family"],
            "source_tree_sha256": first["source_tree_sha256"],
            "sif_sha256": first["sif_sha256"],
            "student_prompt_sha256": first["student_prompt_sha256"],
            "source_path": first["source_path"],
            "sif_path": first["sif_path"],
            "sif_bytes": int(first["sif_bytes"]),
            "verifier_timeout_sec": int(first["verifier_timeout_sec"]),
            "env_class": "termigen_formal_v23_h8_screen",
        })
        source_row = rows.get(task_id)
        if source_row is None:
            raise EvalError(f"heldout Task86 row absent from source Parquet: {task_id}")
        info = source_row.get("extra_info") or {}
        prompt = source_row.get("prompt")
        if source_row.get("env_class") != "termigen_formal_v23_h8_screen":
            raise EvalError(f"unexpected environment class for {task_id}")
        if not isinstance(prompt, list) or len(prompt) != 2 or prompt[1].get("role") != "user":
            raise EvalError(f"malformed frozen student prompt for {task_id}")
        if canonical_sha(prompt) != first["student_prompt_sha256"]:
            raise EvalError(f"frozen student prompt SHA mismatch for {task_id}")
        if hashlib.sha256(str(info.get("task_instruction", "")).encode("utf-8")).hexdigest() != first.get("task_instruction_sha256"):
            raise EvalError(f"frozen task instruction SHA mismatch for {task_id}")
        if info.get("sif_sha256") != first["sif_sha256"] or str(info.get("sif_path")) != first["sif_path"]:
            raise EvalError(f"source Parquet and Task86 environment SIF identity mismatch: {task_id}")
        if "oracle_guideline" in json.dumps(prompt, ensure_ascii=False):
            raise EvalError(f"teacher-only sidecar found in student prompt: {task_id}")

    return {
        "schema": "task86_m0_m2_paired_eval_manifest_v1",
        "status": "FROZEN_BEFORE_FIRST_TASK86_EVAL_MODEL_CALL",
        "scope": "Task86 heldout from the new SFT/GRPO task split; same N20 pool, not external generalization",
        "source_split_manifest_sha256": EXPECTED_SPLIT_SHA256,
        "source_n20_eval_manifest_sha256": EXPECTED_N20_EVAL_MANIFEST_SHA256,
        "source_n20_train_parquet_sha256": EXPECTED_TRAIN_PARQUET_SHA256,
        "source_n20_execution_manifest_sha256": EXPECTED_N20_EXECUTION_MANIFEST_SHA256,
        "split_rule": split["split_rule"],
        "train_task_ids": split["train_task_ids"],
        "heldout_eval_task_ids": split["heldout_eval_task_ids"],
        "models": model_identities,
        "evaluation": {
            "task_count": 10,
            "trajectory_count_per_model": 40,
            "optimizer_updates": 0,
            "critic_calls": 0,
            "teacher_forwards": 0,
            "max_model_calls_per_condition": MODEL_CALL_CEILING_PER_CONDITION,
            "horizon_turns": MAX_TURNS,
            "max_input_tokens": MAX_INPUT_TOKENS,
            "max_generate_tokens_per_turn": MAX_GENERATE_TOKENS_PER_TURN,
            "max_environment_output_chars": MAX_OUTPUT_CHARS,
            "tensor_parallel_size": 4,
            "dtype": "bfloat16",
            "gpu_memory_utilization": 0.4,
            "max_num_seqs": 4,
            "max_num_batched_tokens": 4096,
            "enable_chunked_prefill": True,
            "enable_prefix_caching": False,
            "enforce_eager": True,
            "trust_remote_code": False,
            "sampling": expected_sampling,
            "task_seed_slot_order": "frozen Task86 manifest order; same task/seed/slot pairs for M0 and M2",
        },
        "entries": enriched,
    }


def _resource_snapshot() -> dict[str, Any]:
    try:
        gpu = subprocess.run(
            ["nvidia-smi", "--query-gpu=index,uuid,memory.used,utilization.gpu", "--format=csv,noheader,nounits"],
            check=True, capture_output=True, text=True, timeout=15,
        ).stdout.strip().splitlines()
        compute_result = subprocess.run(
            ["nvidia-smi", "--query-compute-apps=pid,process_name,used_memory", "--format=csv,noheader,nounits"],
            check=True, capture_output=True, text=True, timeout=15,
        )
    except Exception as exc:
        raise EvalError(f"cannot obtain a fresh GPU resource snapshot: {exc}") from exc
    devices = []
    for line in gpu:
        fields = [field.strip() for field in line.split(",")]
        if len(fields) != 4:
            raise EvalError(f"malformed nvidia-smi GPU row: {line}")
        devices.append({"index": int(fields[0]), "uuid": fields[1], "memory_used_mib": int(fields[2]), "utilization_percent": int(fields[3])})
    if len(devices) != 8 or tuple(device["uuid"] for device in devices) != EXPECTED_GPU_UUIDS:
        raise EvalError("the eight frozen Task86 GPU UUIDs are not all present in expected order")
    if any(device["memory_used_mib"] != 0 for device in devices):
        raise EvalError("a GPU has nonzero memory usage; Task86 evaluation resource gate fails")
    compute_text = compute_result.stdout.strip()
    compute_rows = [] if not compute_text or "no running processes found" in compute_text.casefold() else [line.strip() for line in compute_text.splitlines() if line.strip()]
    if compute_rows:
        raise EvalError(f"GPU compute PID conflict detected: {compute_rows}")
    process_snapshot = subprocess.run(
        ["ps", "-eo", "user=,pid=,args="], check=True, capture_output=True, text=True, timeout=8
    ).stdout.splitlines()
    conflicting_processes = [
        line.strip() for line in process_snapshot
        if ("task86_grpo_runner.py" in line or "torchrun" in line)
        and "grep" not in line
    ]
    if conflicting_processes:
        raise EvalError(f"concurrent Task86 training/torchrun process detected: {conflicting_processes}")
    memory = shutil.disk_usage(TASK86_ROOT)
    ram = subprocess.run(["free", "-b"], check=True, capture_output=True, text=True, timeout=5).stdout
    mem_line = next((line.split() for line in ram.splitlines() if line.startswith("Mem:")), None)
    if not mem_line or len(mem_line) < 7:
        raise EvalError("cannot parse host RAM availability")
    ram_available = int(mem_line[6])
    if memory.free < DISK_RESERVATION_BYTES + TASK86_EVAL_DISK_GUARD_BYTES:
        raise EvalError("Task86 evaluation disk reserve/guard is not satisfied")
    if ram_available < RAM_MIN_BYTES:
        raise EvalError("Task86 evaluation host RAM reserve is not satisfied")
    docker = subprocess.run(["docker", "ps", "--no-trunc", "--format", "{{.ID}} {{.Names}} {{.Status}}"], capture_output=True, text=True, timeout=8)
    return {
        "timestamp_unix": time.time(),
        "host": subprocess.run(["hostname"], check=True, capture_output=True, text=True, timeout=3).stdout.strip(),
        "gpus": devices,
        "compute_pids": [],
        "docker_ps_read_only": docker.stdout.strip() if docker.returncode == 0 else f"unavailable:{docker.returncode}",
        "docker_note": "No container was entered, stopped, or modified; active containers are not treated as compute unless a GPU compute PID appears.",
        "disk_free_bytes": memory.free,
        "disk_reservation_bytes": DISK_RESERVATION_BYTES,
        "disk_guard_bytes": TASK86_EVAL_DISK_GUARD_BYTES,
        "disk_projected_after_reservation_bytes": memory.free - DISK_RESERVATION_BYTES,
        "ram_available_bytes": ram_available,
        "ram_min_bytes": RAM_MIN_BYTES,
        "user_gpu_access_authorization": "Prior explicit user authorization for this eight-GPU server; no conflicting GPU compute PID in this snapshot.",
    }


def _prepare_runtime_and_probe(*, run_probe: bool) -> tuple[Any, dict[str, Any], dict[str, Any], dict[str, dict[str, Any]]]:
    core = _import_eval_core()
    runtime = core.prepare_checkpoint_eval_runtime()
    split, old_eval, rows, old_entries = _load_rows_and_manifests()
    models = {name: _verify_model(name) for name in ("M0", "M2")}
    # Verify environment and verifier bytes before any model call.
    source_checked: set[str] = set()
    sif_checked: set[str] = set()
    for task_id in split["heldout_eval_task_ids"]:
        row = rows[task_id]
        info = row.get("extra_info") or {}
        entry = old_entries[task_id][0]
        sif = Path(entry["sif_path"])
        source_path = Path(entry["source_path"])
        if not sif.is_file() or sif.stat().st_size != int(entry["sif_bytes"]) or core.sha_file(sif) != entry["sif_sha256"]:
            raise EvalError(f"frozen SIF bytes/hash mismatch: {task_id}")
        sif_checked.add(task_id)
        if not source_path.is_dir() or core.tree_sha(source_path) != entry["source_tree_sha256"]:
            raise EvalError(f"frozen task source tree hash mismatch: {task_id}")
        source_checked.add(task_id)
        if not Path(info.get("tests_path", "")).is_dir() or not os.access(info.get("apptainer_path", ""), os.X_OK):
            raise EvalError(f"frozen verifier or Apptainer missing: {task_id}")
        if int(info.get("agent_timeout_sec", 0)) != 300 or int(info.get("verifier_timeout_sec", 0)) != int(entry["verifier_timeout_sec"]):
            raise EvalError(f"frozen timeout mismatch: {task_id}")

    from transformers import AutoTokenizer
    from formal_v22_stage0a_action_format import ModeAwareTokenizer
    from vllm import SamplingParams
    tokenizers = {}
    tokenizer_file_hashes: dict[str, dict[str, str]] = {}
    for name in ("M0", "M2"):
        model_root = EXPECTED_MODELS[name]["path"]
        tokenizer_file_hashes[name] = {
            filename: core.sha_file(model_root / filename)
            for filename in ("tokenizer.json", "tokenizer_config.json", "chat_template.jinja", "special_tokens_map.json", "added_tokens.json")
        }
        raw = AutoTokenizer.from_pretrained(str(model_root), local_files_only=True, use_fast=True, trust_remote_code=False)
        raw.padding_side = "left"
        tokenizers[name] = ModeAwareTokenizer(raw, "current_thinking")
    if tokenizer_file_hashes["M0"] != tokenizer_file_hashes["M2"]:
        raise EvalError("M0/M2 tokenizer or chat-template files are not byte-identical")
    from terminal_rlsd.termigen_skyrl_env import ENDLESS_SYSTEM_MESSAGE
    token_lengths = {}
    for task_id in split["heldout_eval_task_ids"]:
        prompt = rows[task_id]["prompt"]
        if prompt[0] != {"role": "system", "content": ENDLESS_SYSTEM_MESSAGE}:
            raise EvalError(f"system prompt differs from frozen environment: {task_id}")
        ids0 = tokenizers["M0"].apply_chat_template(prompt, add_generation_prompt=False, tokenize=True)
        ids2 = tokenizers["M2"].apply_chat_template(prompt, add_generation_prompt=False, tokenize=True)
        if ids0 != ids2:
            raise EvalError(f"M0/M2 prompt token IDs differ for {task_id}")
        if not ids0 or len(ids0) > MAX_INPUT_TOKENS:
            raise EvalError(f"prompt length outside frozen context budget for {task_id}")
        token_lengths[task_id] = len(ids0)
    SamplingParams(
        temperature=0.0, top_p=1.0, top_k=-1, min_p=0.0,
        max_tokens=MAX_GENERATE_TOKENS_PER_TURN,
        stop=["</command>", "</action>"], include_stop_str_in_output=True, seed=311,
    )
    torch = __import__("torch")
    if torch.cuda.is_initialized():
        raise EvalError("CPU preflight unexpectedly initialized CUDA")

    eval_manifest = _build_eval_manifest(split, old_eval, rows, old_entries, models)
    if run_probe:
        core.ROOT = PROBE_ROOT
        probe_task = split["heldout_eval_task_ids"][0]
        probe = core.run_model_free_adapter_probe({probe_task: rows[probe_task]})
        if probe.get("status") != "N20_TERMIGEN_ADAPTER_MODULE_MODEL_FREE_PASS" or probe.get("command_returncode") != 0 or float(probe.get("pristine_verifier_reward", -1)) != 0.0:
            raise EvalError("Task86 model-free environment/verifier probe failed")
    else:
        probe_path = STATUS_ROOT / "MODEL_FREE_VERIFIER_PROBE.json"
        if not probe_path.is_file():
            raise EvalError("Task86 CPU environment/verifier probe attestation is missing")
        probe = json.loads(probe_path.read_text(encoding="utf-8"))
    return core, runtime, {
        "status": "TASK86_M0_M2_CPU_PREFLIGHT_PASS",
        "scope": "model-free; no Qwen model loaded, no generation, optimizer, or evaluation calls",
        "task86_split_sha256": EXPECTED_SPLIT_SHA256,
        "n20_eval_manifest_sha256": EXPECTED_N20_EVAL_MANIFEST_SHA256,
        "source_train_parquet_sha256": EXPECTED_TRAIN_PARQUET_SHA256,
        "n20_eval_core_sha256": EXPECTED_N20_EVAL_CORE_SHA256,
        "python_runtime": runtime,
        "model_identities": models,
        "tokenizer_files": tokenizer_file_hashes,
        "tokenizer_ids_equal_for_all_heldout_tasks": True,
        "tokenized_prompt_lengths": token_lengths,
        "source_trees_verified": len(source_checked),
        "sif_files_verified": len(sif_checked),
        "model_free_environment_verifier_probe": probe,
        "evaluation_manifest_sha256": canonical_sha(eval_manifest),
        "model_loads": 0,
        "model_calls": 0,
        "generation_requests": 0,
        "optimizer_updates": 0,
        "critic_calls": 0,
        "teacher_forwards": 0,
        "endpoint_evaluations": 0,
    }, eval_manifest


def _condition_paths(condition: str) -> dict[str, Path]:
    return {
        "preflight": STATUS_ROOT / f"{condition}_preflight.json",
        "resource": STATUS_ROOT / f"{condition}_resource_gate.json",
        "claim": STATUS_ROOT / f"{condition}_EVAL_CLAIM.json",
        "run": RUNS_ROOT / condition,
    }


def mode_cpu_prepare() -> None:
    common_path = STATUS_ROOT / "CPU_PREFLIGHT.json"
    if common_path.exists() or TASK86_EVAL_MANIFEST_PATH.exists() or (PROBE_ROOT / "runtime").exists():
        raise EvalError("Task86 eval CPU-preparation output already exists; refusing overwrite")
    core, runtime, report, manifest = _prepare_runtime_and_probe(run_probe=True)
    write_exclusive_json(STATUS_ROOT / "MODEL_FREE_VERIFIER_PROBE.json", report["model_free_environment_verifier_probe"])
    TASK86_EVAL_MANIFEST_PATH.parent.mkdir(parents=True, exist_ok=True)
    raw_manifest = (json.dumps(manifest, sort_keys=True, indent=2, ensure_ascii=False) + "\n").encode("utf-8")
    write_exclusive_json(TASK86_EVAL_MANIFEST_PATH, manifest)
    report["evaluation_manifest_file_sha256"] = sha256_file(TASK86_EVAL_MANIFEST_PATH)
    report["evaluation_manifest_file_bytes"] = len(raw_manifest)
    report["harness_sha256"] = sha256_file(Path(__file__).resolve())
    report["runner_status"] = "NO_MODEL_CALL_AUTH_CLAIM_CREATED"
    write_exclusive_json(common_path, report)
    print(json.dumps(report, sort_keys=True, indent=2), flush=True)


def mode_preflight(condition: str) -> None:
    paths = _condition_paths(condition)
    if any(path.exists() or path.is_symlink() for path in (paths["preflight"], paths["resource"], paths["claim"], paths["run"])):
        raise EvalError(f"condition has prior evidence/output; no preflight reuse: {condition}")
    common_path = STATUS_ROOT / "CPU_PREFLIGHT.json"
    if not common_path.is_file() or not TASK86_EVAL_MANIFEST_PATH.is_file():
        raise EvalError("Task86 CPU preparation must PASS before per-condition preflight")
    common = json.loads(common_path.read_text(encoding="utf-8"))
    if common.get("status") != "TASK86_M0_M2_CPU_PREFLIGHT_PASS":
        raise EvalError("common M0/M2 CPU preflight not PASS")
    if condition == "M2":
        m0_summary = RUNS_ROOT / "M0/summary.json"
        if not m0_summary.is_file():
            raise EvalError("M2 evaluation is sequenced after a complete M0 evaluation")
        m0 = json.loads(m0_summary.read_text(encoding="utf-8"))
        if m0.get("status") != "TASK86_M0_EVAL_COMPLETE" or m0.get("completed_trajectories") != 40:
            raise EvalError("M0 paired evaluation did not complete 40/40; do not run M2")
    core, runtime, current, manifest = _prepare_runtime_and_probe(run_probe=False)
    manifest_sha = sha256_file(TASK86_EVAL_MANIFEST_PATH)
    if manifest_sha != common.get("evaluation_manifest_file_sha256"):
        raise EvalError("frozen paired evaluation manifest changed")
    if json.loads(TASK86_EVAL_MANIFEST_PATH.read_text(encoding="utf-8")) != manifest:
        raise EvalError("reconstructed paired evaluation manifest differs from frozen bytes")
    resources = _resource_snapshot()
    model = current["model_identities"][condition]
    preflight = {
        "status": "TASK86_EVAL_PREFLIGHT_PASS",
        "condition": condition,
        "issue_authorization": "Back2p/RLSD-Terminal#1 comment 6240586357; one pass per condition",
        "scope": common["scope"],
        "evaluation_manifest_sha256": manifest_sha,
        "source_parquet_sha256": EXPECTED_TRAIN_PARQUET_SHA256,
        "n20_eval_core_sha256": EXPECTED_N20_EVAL_CORE_SHA256,
        "harness_sha256": sha256_file(Path(__file__).resolve()),
        "model": model,
        "runtime": runtime,
        "decode_and_environment_settings_sha256": canonical_sha(manifest["evaluation"]),
        "trajectory_count": 40,
        "maximum_model_calls": MODEL_CALL_CEILING_PER_CONDITION,
        "optimizer_updates": 0,
        "critic_calls": 0,
        "teacher_forwards": 0,
        "resource_snapshot_sha256": canonical_sha(resources),
        "free_bytes": resources["disk_free_bytes"],
        "created_unix": time.time(),
    }
    write_exclusive_json(paths["resource"], resources)
    write_exclusive_json(paths["preflight"], preflight)
    print(json.dumps({"preflight": preflight, "resources": resources}, sort_keys=True, indent=2), flush=True)


def mode_launch(condition: str) -> None:
    paths = _condition_paths(condition)
    preflight_path = paths["preflight"]
    if not preflight_path.is_file() or not paths["resource"].is_file():
        raise EvalError("fresh condition preflight/resource gate is missing")
    if paths["claim"].exists() or paths["claim"].is_symlink() or paths["run"].exists() or paths["run"].is_symlink():
        raise EvalError("evaluation claim or output already exists; no retry/resume")
    core, runtime, current, manifest = _prepare_runtime_and_probe(run_probe=False)
    common = json.loads((STATUS_ROOT / "CPU_PREFLIGHT.json").read_text(encoding="utf-8"))
    preflight = json.loads(preflight_path.read_text(encoding="utf-8"))
    frozen_manifest_sha = sha256_file(TASK86_EVAL_MANIFEST_PATH)
    if frozen_manifest_sha != common.get("evaluation_manifest_file_sha256"):
        raise EvalError("paired evaluation manifest SHA mismatch before claim")
    if preflight.get("harness_sha256") != sha256_file(Path(__file__).resolve()):
        raise EvalError("evaluator harness changed after preflight")
    if preflight.get("model") != current["model_identities"][condition]:
        raise EvalError("model tree/config changed after per-condition preflight")
    if preflight.get("evaluation_manifest_sha256") != frozen_manifest_sha:
        raise EvalError("preflight is bound to another evaluation manifest")
    if condition == "M2":
        m0_summary = RUNS_ROOT / "M0/summary.json"
        if not m0_summary.is_file():
            raise EvalError("M2 evaluation is sequenced after a complete M0 evaluation")
        m0 = json.loads(m0_summary.read_text(encoding="utf-8"))
        if m0.get("status") != "TASK86_M0_EVAL_COMPLETE" or m0.get("completed_trajectories") != 40:
            raise EvalError("M0 paired evaluation did not complete 40/40; do not run M2")
    entries = json.loads(TASK86_EVAL_MANIFEST_PATH.read_text(encoding="utf-8"))["entries"]
    split, old_eval, rows, old_entries_by_task = _load_rows_and_manifests()
    heldout_rows = {task: rows[task] for task in split["heldout_eval_task_ids"]}
    resources = _resource_snapshot()
    if resources["disk_free_bytes"] < DISK_RESERVATION_BYTES + TASK86_EVAL_DISK_GUARD_BYTES:
        raise EvalError("fresh disk reserve failed immediately before claim")
    # The one-shot claim is the last persistent action before invoking the
    # frozen inference loop; any error from here consumes the condition.
    claim = {
        "status": "TASK86_EVAL_CLAIM_CONSUMED",
        "condition": condition,
        "issue_authorization": "Back2p/RLSD-Terminal#1 comment 6240586357",
        "manifest_sha256": frozen_manifest_sha,
        "preflight_sha256": sha256_file(preflight_path),
        "harness_sha256": sha256_file(Path(__file__).resolve()),
        "evaluator_core_sha256": EXPECTED_N20_EVAL_CORE_SHA256,
        "model": current["model_identities"][condition],
        "resource_snapshot": resources,
        "max_trajectories": 40,
        "max_model_calls": MODEL_CALL_CEILING_PER_CONDITION,
        "optimizer_updates": 0,
        "critic_calls": 0,
        "teacher_forwards": 0,
        "consumed_unix": time.time(),
        "no_retry_or_resume": True,
    }
    write_exclusive_json(paths["claim"], claim)

    model = EXPECTED_MODELS[condition]
    core.MODEL = model["path"]
    core.RUN_DIR = paths["run"]
    core.PREFLIGHT_PATH = preflight_path
    core.CONDITION = f"TASK86_{condition}_TASK83_MERGED_SFT_ZERO_UPDATE" if condition == "M0" else "TASK86_M2_TERMINAL_SFT_RECOVERY03_17_UPDATES"
    core.SUMMARY_STATUS = f"TASK86_{condition}_EVAL_COMPLETE"
    core.EVALUATION_SCOPE = "TASK86_HELDOUT_FROM_NEW_SFT_AND_GRPO_N20_POOL_NOT_EXTERNAL_GENERALIZATION"
    core.PARENT_TRAINING_UPDATES = model["parent_task86_updates"]
    core.CHECKPOINT_TREE_SHA256 = model["tree_sha256"]
    core.PARENT_TRAINING_EVIDENCE = {
        "model_lineage": model["parent_training_evidence"],
        "task86_eval_training_updates": model["parent_task86_updates"],
        "eval_optimizer_updates": 0,
    }
    core.EXPECTED_MANIFEST_SHA256 = frozen_manifest_sha
    core.EXPECTED_PARQUET_SHA256 = EXPECTED_TRAIN_PARQUET_SHA256
    core.EXPECTED_MODEL_CONFIG_SHA256 = model["config_sha256"]
    core.DISK_GUARD_BYTES = TASK86_EVAL_DISK_GUARD_BYTES
    core.VLLM_HF_OVERRIDES = {}
    core.EVALUATION_RUNTIME_EVIDENCE = {
        "task86_harness_sha256": sha256_file(Path(__file__).resolve()),
        "task86_manifest_sha256": frozen_manifest_sha,
        "pinned_n20_evaluator_core_sha256": EXPECTED_N20_EVAL_CORE_SHA256,
        "runtime": runtime,
        "claim_sha256": sha256_file(paths["claim"]),
        "resource_snapshot_sha256": canonical_sha(resources),
    }
    core.MAX_INPUT_TOKENS = MAX_INPUT_TOKENS
    core.MAX_GENERATE_TOKENS_PER_TURN = MAX_GENERATE_TOKENS_PER_TURN
    core.MAX_TURNS = MAX_TURNS
    core.MAX_OUTPUT_CHARS = MAX_OUTPUT_CHARS
    core.MODEL_CALL_CEILING = MODEL_CALL_CEILING_PER_CONDITION
    # run_base receives the legacy row schema, with n20_task_order set to the
    # unique Task86 frozen manifest order to avoid per-task/slot path collisions.
    core.run_base(
        json.loads(TASK86_EVAL_MANIFEST_PATH.read_text(encoding="utf-8")),
        entries,
        heldout_rows,
        {**preflight, "free_bytes": resources["disk_free_bytes"], "evaluator_script_sha256": EXPECTED_N20_EVAL_CORE_SHA256},
    )
    summary = json.loads((paths["run"] / "summary.json").read_text(encoding="utf-8"))
    if summary.get("status") != f"TASK86_{condition}_EVAL_COMPLETE" or summary.get("completed_trajectories") != 40:
        raise EvalError("paired evaluation ended without the exact 40-trajectory complete summary")
    if int(summary.get("model_calls", -1)) > MODEL_CALL_CEILING_PER_CONDITION:
        raise EvalError("evaluation exceeded the structural H8 generation-request ceiling")


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--mode", choices=("cpu-prepare", "preflight", "launch"), required=True)
    parser.add_argument("--condition", choices=("M0", "M2"))
    args = parser.parse_args()
    if args.mode == "cpu-prepare":
        if args.condition:
            parser.error("--condition is not used with cpu-prepare")
        mode_cpu_prepare()
        return
    if not args.condition:
        parser.error("--condition M0 or M2 is required")
    if args.mode == "preflight":
        mode_preflight(args.condition)
    else:
        mode_launch(args.condition)


if __name__ == "__main__":
    try:
        main()
    except Exception as exc:
        print(json.dumps({"status": "TASK86_EVAL_FAIL_CLOSED", "error_type": type(exc).__name__, "error": str(exc)}, sort_keys=True), file=sys.stderr, flush=True)
        raise
