#!/usr/bin/env python3
"""Task98-only one-shot evaluator for the frozen Task86 DEV40 protocol.

The actual inference/environment loop is the byte-pinned, previously successful
N20 evaluator core, called through a distinct Task98 adapter. Importing and
preflight are model-free; the evaluator claim is created only by ``launch``.
"""
from __future__ import annotations

import argparse
import hashlib
import importlib.util
import json
import os
from pathlib import Path
import shutil
import stat
import subprocess
import sys
import time
from typing import Any, Mapping

HERE = Path(__file__).resolve().parent
HANDOFF = HERE.parents[1]
for _path in (str(HERE), str(HANDOFF / "task98r" / "runtime")):
    if _path not in sys.path:
        sys.path.insert(0, _path)

import task98_grpo_preflight as pf
from task98_provenance import artifact_tree_identity
from task98_prod_provenance import (
    EXPECTED_FSDP_EXPORT_CONFIG_SHA256,
    validate_evaluation_model_binding,
    validate_grpo_completion_receipt,
)
from task98_merge_executor import verify_seven_shard_index

REFERENCE_PATH = HERE / "task98_m3_eval_reference.py"
REFERENCE_SHA256 = "3bf806123707dfa024b0fca030186ddcec835bf5b1d0f0437ee0ebeb2048125a"
N20_CORE_SHA256 = "bc0c990c4da9c7eeb97e2ebcbacba3760f8555180281b4ab3cb47764ad9bb272"
DEV40_SHA256 = "abe54595a3d746c5e8259169257c68f11931ad0896c3a236348651ea8d5f96d4"
M0_TREE_SHA256 = "54d03d8193142a59c7ca05cc15cf504d64bd64d52583ebb340871bb4675e43db"
M0_CONFIG_SHA256 = "f7c4eadfbbf522470667b797a3c89be2524832d2d599797248dc304fff447c30"
FSDP_EXPORT_CONFIG_SHA256 = EXPECTED_FSDP_EXPORT_CONFIG_SHA256
VLLM_HF_OVERRIDES = {"architectures": ["Qwen3ForCausalLM"]}
TASK98_ROOT = pf.TASK98_ROOT
EVALS_ROOT = TASK98_ROOT / "evaluations"
DISK_BASE_RESERVE = 128 * 1024**3
DISK_MODEL_EXPORT_ALLOWANCE = 2 * 16_397_432_912
DISK_GUARD = 64 * 1024**3
DISK_EVAL_LOG_ALLOWANCE = 1 * 1024**3
RAM_MIN = 128 * 1024**3
MAX_SLOTS = 40
MAX_MODEL_CALLS = 320
EXPECTED_GPU_UUIDS = pf.EXPECTED_GPU_UUIDS


class EvalError(RuntimeError):
    pass


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with Path(path).open("rb") as stream:
        for block in iter(lambda: stream.read(4 * 1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest()


def _verify_n20_core(harness: Any) -> str:
    """Verify the evaluator core through the module that owns its path."""
    expected = str(harness.EXPECTED_N20_EVAL_CORE_SHA256)
    if expected != N20_CORE_SHA256:
        raise EvalError("Task86 harness and Task98 adapter disagree on the frozen N20 core SHA256")
    core_path = Path(harness.N20_EVAL_CORE)
    if core_path.is_symlink() or not core_path.is_file():
        raise EvalError("Task86 harness N20 evaluator core is absent or indirect")
    observed = sha256_file(core_path)
    if observed != N20_CORE_SHA256:
        raise EvalError(f"Task98 N20 evaluator core SHA256 differs from the frozen value: {observed}")
    return observed


def canonical_bytes(value: Any) -> bytes:
    return (json.dumps(value, sort_keys=True, separators=(",", ":"),
                       ensure_ascii=False) + "\n").encode("utf-8")


def canonical_sha(value: Any) -> str:
    return hashlib.sha256(canonical_bytes(value).rstrip(b"\n")).hexdigest()


def write_exclusive_json(path: Path, value: Mapping[str, Any]) -> str:
    path.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
    raw = (json.dumps(dict(value), sort_keys=True, indent=2, ensure_ascii=False) + "\n").encode()
    fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
    try:
        with os.fdopen(fd, "wb", closefd=False) as stream:
            stream.write(raw)
            stream.flush()
            os.fsync(fd)
    finally:
        os.close(fd)
    dir_fd = os.open(path.parent, os.O_RDONLY)
    try:
        os.fsync(dir_fd)
    finally:
        os.close(dir_fd)
    return hashlib.sha256(raw).hexdigest()


def _load_reference():
    if REFERENCE_PATH.is_symlink() or not REFERENCE_PATH.is_file():
        raise EvalError("Task98 frozen Task86 evaluator reference is absent or indirect")
    observed = sha256_file(REFERENCE_PATH)
    if observed != REFERENCE_SHA256:
        raise EvalError(f"Task98 frozen Task86 evaluator reference SHA mismatch: {observed}")
    spec = importlib.util.spec_from_file_location("task98_frozen_task86_m3_eval_reference", REFERENCE_PATH)
    if spec is None or spec.loader is None:
        raise EvalError("cannot import the frozen Task86 M3 evaluator reference")
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module
    spec.loader.exec_module(module)
    return module


def _attempt_paths(eval_id: str) -> dict[str, Path]:
    if eval_id not in {"eval-01", "eval-02"}:
        raise EvalError("Task98 permits only the predeclared eval-01 or technical replacement eval-02")
    root = EVALS_ROOT / eval_id
    return {"root": root, "manifest": root / "TASK98_DEV40_MANIFEST.json",
            "preflight": root / "TASK98_EVAL_PREFLIGHT.json",
            "claim": root / "TASK98_DEV40_EVAL_CLAIM.json",
            "run": root / "run", "receipt": root / "TASK98_DEV40_EVAL_RECEIPT.json"}


def _model_identity(model_root: Path) -> dict[str, Any]:
    root = Path(model_root)
    if not root.is_absolute() or root.is_symlink() or not root.is_dir():
        raise EvalError("Task98 final GRPO export root is missing, indirect, or non-absolute")
    identity = artifact_tree_identity(root)
    if len(identity["files"]) < 10:
        raise EvalError("Task98 final model tree is implausibly incomplete")
    config_sha = sha256_file(root / "config.json")
    if config_sha != FSDP_EXPORT_CONFIG_SHA256:
        raise EvalError("Task98 final model config differs from the byte-pinned Task86 FSDP export")
    config = json.loads((root / "config.json").read_text(encoding="utf-8"))
    if config.get("model_type") != "qwen3" or config.get("architectures") != ["FSDPQwen3ForCausalLM"]:
        raise EvalError("Task98 final model config does not match the verified Qwen3 FSDP export metadata")
    shard_info = verify_seven_shard_index(root)
    index = json.loads((root / "model.safetensors.index.json").read_text(encoding="utf-8"))
    expected_shards = {row["path"] for row in shard_info["shards"]}
    if set(index.get("weight_map", {}).values()) != expected_shards:
        raise EvalError("Task98 final export shard index has unbound/missing files")
    return {"model_root": str(root.resolve(strict=True)),
            "tree_hash_algorithm": identity["algorithm"],
            "tree_sha256": identity["tree_sha256"], "tree_bytes": identity["bytes"],
            "files": identity["files"], "config_sha256": config_sha,
            "shard_index": shard_info}


def _check_tokenizer_identity(reference: Any, model_root: Path,
                              rows: Mapping[str, Mapping[str, Any]]) -> dict[str, Any]:
    from transformers import AutoTokenizer
    from formal_v22_stage0a_action_format import ModeAwareTokenizer

    m0_root = reference.EXPECTED_MODELS["M0"]["path"]
    names = ("tokenizer.json", "tokenizer_config.json", "chat_template.jinja",
             "special_tokens_map.json", "added_tokens.json")
    baseline = {name: sha256_file(m0_root / name) if (m0_root / name).is_file() else None
                for name in names}
    candidate = {name: sha256_file(model_root / name) if (model_root / name).is_file() else None
                 for name in names}
    if candidate != baseline:
        raise EvalError("Task98 final export tokenizer/template files differ from frozen M0")
    tokenizer = AutoTokenizer.from_pretrained(str(model_root), local_files_only=True,
                                              use_fast=True, trust_remote_code=False)
    tokenizer.padding_side = "left"
    wrapped = ModeAwareTokenizer(tokenizer, "current_thinking")
    per_task = {}
    for task_id, row in rows.items():
        prompt = row["prompt"]
        ids = wrapped.apply_chat_template(prompt, add_generation_prompt=False, tokenize=True)
        if not ids or len(ids) > reference.MAX_INPUT_TOKENS:
            raise EvalError(f"Task98 DEV prompt violates frozen token budget: {task_id}")
        per_task[task_id] = len(ids)
    from transformers import AutoConfig
    from vllm.model_executor.models import ModelRegistry
    model_config = AutoConfig.from_pretrained(str(model_root), local_files_only=True,
                                              trust_remote_code=False)
    _, raw_resolution = ModelRegistry.inspect_model_cls(model_config.architectures)
    _, override_resolution = ModelRegistry.inspect_model_cls(VLLM_HF_OVERRIDES["architectures"])
    if raw_resolution != "TransformersForCausalLM" or override_resolution != "Qwen3ForCausalLM":
        raise EvalError(f"Task98 vLLM model registry resolution mismatch: raw={raw_resolution}, override={override_resolution}")
    import torch
    if torch.cuda.is_initialized():
        raise EvalError("Task98 evaluator model-free tokenizer preflight initialized CUDA")
    return {"tokenizer_files_match_m0": True, "tokenizer_file_hashes": candidate,
            "heldout_prompt_count": len(per_task), "tokenized_prompt_lengths": per_task,
            "vllm_architecture_resolution": {
                "raw_export_architecture": model_config.architectures,
                "raw_resolution": raw_resolution,
                "hf_overrides": VLLM_HF_OVERRIDES,
                "normalized_resolution": override_resolution,
            },
            "model_loads": 0, "model_calls": 0, "generation_requests": 0,
            "optimizer_updates": 0, "cuda_initialized": False}


def _target_fs(path: Path) -> dict[str, Any]:
    target = Path(path)
    if not target.is_absolute() or target.is_symlink():
        raise EvalError("Task98 evaluation target filesystem path must be absolute and non-symlink")
    parent = target
    while not parent.exists():
        parent = parent.parent
    parent = parent.resolve(strict=True)
    usage = shutil.disk_usage(parent)
    device = os.stat(parent, follow_symlinks=False).st_dev
    required = DISK_BASE_RESERVE + DISK_MODEL_EXPORT_ALLOWANCE + DISK_GUARD + DISK_EVAL_LOG_ALLOWANCE
    if usage.free < required:
        raise EvalError(f"Task98 actual DEV output filesystem is below reserve: free={usage.free}, required={required}")
    return {"target_path": str(target.resolve(strict=False)),
            "checked_parent": str(parent), "device_id": int(device),
            "free_bytes": int(usage.free), "required_bytes": int(required),
            "base_reserve_bytes": DISK_BASE_RESERVE,
            "two_model_export_allowance_bytes": DISK_MODEL_EXPORT_ALLOWANCE,
            "effective_guard_bytes": DISK_GUARD,
            "evaluation_logs_allowance_bytes": DISK_EVAL_LOG_ALLOWANCE}


def _resource_gate(target_path: Path, harness: Any | None = None) -> dict[str, Any]:
    harness = harness or _load_reference()._load_harness()
    snapshot = harness._resource_snapshot()
    devices = snapshot.get("gpus", [])
    if len(devices) != 8 or tuple(item.get("uuid") for item in devices) != EXPECTED_GPU_UUIDS:
        raise EvalError("Task98 DEV40 requires the exact eight frozen GPU UUIDs")
    if any(int(item.get("memory_used_mib", -1)) != 0 for item in devices):
        raise EvalError("Task98 DEV40 GPU resource gate found allocated memory")
    if snapshot.get("compute_pids"):
        raise EvalError("Task98 DEV40 GPU resource gate found a compute process")
    ps = subprocess.run(["ps", "-eo", "pid=,args="], check=True,
                        capture_output=True, text=True, timeout=10)
    own_pid = os.getpid()
    task98_processes = []
    for line in ps.stdout.splitlines():
        stripped = line.strip()
        if not stripped:
            continue
        fields = stripped.split(maxsplit=1)
        if len(fields) != 2 or int(fields[0]) == own_pid:
            continue
        command = fields[1]
        if any(name in command for name in ("task98_prod_runner.py", "task98_grpo_runner.py",
                                            "task98_sft_executor.py", "torchrun")):
            task98_processes.append({"pid": int(fields[0]), "command": command})
    if task98_processes:
        raise EvalError(f"Task98 conflicting train/runner processes are live: {task98_processes}")
    if int(snapshot.get("ram_available_bytes", 0)) < RAM_MIN:
        raise EvalError("Task98 DEV40 host RAM is below the frozen 128 GiB reserve")
    target_fs = _target_fs(target_path)
    snapshot.update({"task98_target_filesystem": target_fs,
                     "task98_target_disk_free_bytes": target_fs["free_bytes"],
                     "task98_model_calls": 0, "task98_optimizer_updates": 0})
    return snapshot


def _prepare_inputs(model_root: Path) -> tuple[Any, dict[str, Any], dict[str, Any], dict[str, Any], dict[str, dict[str, Any]]]:
    reference = _load_reference()
    # Runtime/data helpers belong to the separately pinned Task86 harness.
    # The successful M3 adapter loads that harness by its frozen SHA; it does
    # not re-export the harness helper functions itself.
    harness = reference._load_harness()
    core, runtime, cpu_report, eval_manifest = harness._prepare_runtime_and_probe(run_probe=False)
    manifest_path = harness.TASK86_EVAL_MANIFEST_PATH
    manifest_file_sha = sha256_file(manifest_path)
    if manifest_file_sha != DEV40_SHA256:
        raise EvalError(f"Task98 frozen DEV40 manifest file SHA mismatch: {manifest_file_sha}")
    if json.loads(manifest_path.read_text(encoding="utf-8")) != eval_manifest:
        raise EvalError("reconstructed Task86 DEV40 manifest differs from its frozen bytes")
    split, old_eval, rows, old_entries = harness._load_rows_and_manifests()
    entries = list(eval_manifest["entries"])
    heldout_ids = list(split["heldout_eval_task_ids"])
    if (len(entries) != MAX_SLOTS or len({(str(row["task_id"]), int(row["eval_seed"]), int(row["eval_slot"])) for row in entries}) != MAX_SLOTS
            or len(heldout_ids) != 10 or len(set(heldout_ids)) != 10):
        raise EvalError("Task98 frozen evaluator does not resolve to exactly 40 unique DEV slots over 10 tasks")
    if set(heldout_ids) & set(split["train_task_ids"]):
        raise EvalError("Task98 DEV tasks overlap frozen GRPO training tasks")
    heldout_rows = {task: rows[task] for task in heldout_ids}
    model = _model_identity(model_root)
    tokenizer = _check_tokenizer_identity(harness, Path(model["model_root"]), heldout_rows)
    n20_core_sha256 = _verify_n20_core(harness)
    return core, runtime, cpu_report, {
        "source_dev40_manifest_sha256": manifest_file_sha,
        "source_split_manifest_sha256": harness.EXPECTED_SPLIT_SHA256,
        "source_n20_manifest_sha256": harness.EXPECTED_N20_EVAL_MANIFEST_SHA256,
        "source_parquet_sha256": harness.EXPECTED_TRAIN_PARQUET_SHA256,
        "task98_evaluator_reference_sha256": sha256_file(REFERENCE_PATH),
        "task86_eval_harness_sha256": reference.EXPECTED_EVAL_HARNESS_SHA256,
        "n20_evaluator_core_sha256": n20_core_sha256,
        "entries": entries,
        "task_ids_in_manifest_order": [str(row["task_id"]) for row in entries],
        "canonical_slot_keys": [[str(row["task_id"]), int(row["eval_seed"]), int(row["eval_slot"])] for row in entries],
        "evaluation_settings": eval_manifest["evaluation"],
        "model": model,
        "tokenizer_preflight": tokenizer,
        "heldout_rows": heldout_rows,
        "source_manifest": eval_manifest,
        "split_manifest": split,
        "old_eval_manifest": old_eval,
        "old_entries_by_task": old_entries,
        "limits": {"max_input_tokens": harness.MAX_INPUT_TOKENS,
                   "max_generate_tokens_per_turn": harness.MAX_GENERATE_TOKENS_PER_TURN,
                   "max_turns": harness.MAX_TURNS,
                   "max_output_chars": harness.MAX_OUTPUT_CHARS},
    }, heldout_rows


def preflight(*, eval_id: str, grpo_receipt_path: Path) -> dict[str, Any]:
    paths = _attempt_paths(eval_id)
    if any(path.exists() or path.is_symlink() for path in paths.values()):
        raise EvalError(f"Task98 evaluation attempt already has evidence/output; no reuse: {eval_id}")
    receipt = json.loads(grpo_receipt_path.read_text(encoding="utf-8"))
    grpo_identity = validate_grpo_completion_receipt(receipt)
    final_model = grpo_identity["final_model_identity"]
    if int(receipt.get("applied_global_updates", -1)) != 5 or int(receipt.get("fresh_rollouts", -1)) != 80:
        raise EvalError("Task98 DEV40 requires a complete validated 5-update/80-rollout GRPO receipt")
    model_root = Path(str(final_model["model_root"]))
    validate_evaluation_model_binding(
        model_role="TASK98_GRPO_FINAL", model_root=str(final_model["model_root"]),
        model_tree_sha256=str(final_model["model_tree_sha256"]),
        model_config_sha256=str(final_model["model_config_sha256"]),
        model_receipt_sha256=str(final_model["model_receipt_sha256"]),
        grpo_identity=grpo_identity,
    )
    core, runtime, cpu_report, prepared, heldout_rows = _prepare_inputs(model_root)
    if prepared["model"]["tree_sha256"] != final_model.get("model_tree_sha256"):
        raise EvalError("Task98 final model tree changed after GRPO completion receipt")
    if receipt.get("train_dev_disjoint") is not True:
        raise EvalError("Task98 GRPO completion receipt lacks TRAIN10/DEV10 disjointness evidence")
    target_fs = _target_fs(paths["root"])
    # Use the exact SHA-pinned Task86 harness whose runtime was resolved above.
    # ``harness`` must be bound in this scope; a previous version referenced
    # the name without loading it, aborting before an evaluator claim existed.
    reference = _load_reference()
    harness = reference._load_harness()
    resources = _resource_gate(paths["root"], harness)
    # Freeze the exact manifest consumed by this run. Keep the source Task86
    # manifest bytes untouched; the Task98 wrapper adds only its provenance.
    task98_manifest = {
        "schema": "task98_prod_frozen_task86_dev40_manifest_v1",
        "status": "TASK98_FROZEN_DEV40_READY",
        "source_manifest_file_sha256": prepared["source_dev40_manifest_sha256"],
        "task98_grpo_receipt_sha256": sha256_file(grpo_receipt_path),
        "task98_model_tree_sha256": prepared["model"]["tree_sha256"],
        "task98_evaluator_reference_sha256": prepared["task98_evaluator_reference_sha256"],
        "n20_evaluator_core_sha256": prepared["n20_evaluator_core_sha256"],
        "entries": prepared["entries"],
        "evaluation_settings": prepared["evaluation_settings"],
        "optimizer_updates": 0, "critic_calls": 0, "teacher_forwards": 0,
        "max_trajectories": MAX_SLOTS, "max_model_calls": MAX_MODEL_CALLS,
    }
    manifest_sha = write_exclusive_json(paths["manifest"], task98_manifest)
    preflight_row = {
        "schema": "task98_dev40_preflight_v1", "status": "TASK98_DEV40_PREFLIGHT_PASS",
        "eval_id": eval_id, "attempt_root": str(paths["root"]),
        "target_output_path": str(paths["run"]),
        "target_filesystem": target_fs,
        "resource_snapshot": resources,
        "task98_manifest_path": str(paths["manifest"]),
        "task98_manifest_file_sha256": manifest_sha,
        "task86_dev40_manifest_sha256": prepared["source_dev40_manifest_sha256"],
        "task86_split_manifest_sha256": prepared["source_split_manifest_sha256"],
        "task86_n20_manifest_sha256": prepared["source_n20_manifest_sha256"],
        "task86_train_parquet_sha256": prepared["source_parquet_sha256"],
        "task86_evaluator_reference_sha256": prepared["task98_evaluator_reference_sha256"],
        "vllm_architecture_resolution": prepared["tokenizer_preflight"]["vllm_architecture_resolution"],
        "n20_evaluator_core_sha256": prepared["n20_evaluator_core_sha256"],
        "model": prepared["model"], "tokenizer_preflight": prepared["tokenizer_preflight"],
        "grpo_receipt_path": str(grpo_receipt_path.resolve(strict=True)),
        "grpo_receipt_sha256": sha256_file(grpo_receipt_path),
        "runtime": runtime,
        "task86_model_free_verifier_probe_sha256": canonical_sha(cpu_report["model_free_environment_verifier_probe"]),
        "trajectory_count": MAX_SLOTS, "maximum_model_calls": MAX_MODEL_CALLS,
        "optimizer_updates": 0, "critic_calls": 0, "teacher_forwards": 0,
        "created_unix": time.time(),
        "model_loads": 0, "forward_calls": 0, "generation_requests": 0,
        "endpoint_evaluations": 0,
    }
    preflight_sha = write_exclusive_json(paths["preflight"], preflight_row)
    return {"status": preflight_row["status"], "eval_id": eval_id,
            "manifest_sha256": manifest_sha, "preflight_sha256": preflight_sha,
            "target_filesystem": target_fs, "resource_snapshot": resources,
            "model_tree_sha256": prepared["model"]["tree_sha256"],
            "task86_dev40_manifest_sha256": prepared["source_dev40_manifest_sha256"],
            "task86_evaluator_reference_sha256": prepared["task98_evaluator_reference_sha256"],
            "n20_evaluator_core_sha256": prepared["n20_evaluator_core_sha256"],
            "model_loads": 0, "generation_requests": 0, "optimizer_updates": 0,
            "endpoint_evaluations": 0, "claim_created": False}


def _validate_result(paths: Mapping[str, Path], entries: list[dict[str, Any]], summary: Mapping[str, Any]) -> dict[str, Any]:
    trajectory_path = paths["run"] / "trajectories.jsonl"
    output_path = paths["run"] / "assistant_outputs.jsonl"
    if not trajectory_path.is_file() or trajectory_path.is_symlink() or not output_path.is_file() or output_path.is_symlink():
        raise EvalError("Task98 DEV40 result ledger/output is absent or indirect")
    rows = [json.loads(line) for line in trajectory_path.read_text(encoding="utf-8").splitlines() if line]
    if len(rows) != MAX_SLOTS or int(summary.get("completed_trajectories", -1)) != MAX_SLOTS:
        raise EvalError("Task98 DEV40 did not complete exactly 40 canonical trajectories")
    expected = [(str(row["task_id"]), int(row["eval_seed"]), int(row["eval_slot"])) for row in entries]
    observed = [(str(row["task_id"]), int(row["eval_seed"]), int(row["eval_slot"])) for row in rows]
    if observed != expected or len(set(observed)) != MAX_SLOTS:
        raise EvalError("Task98 DEV40 trajectory ledger does not exactly match frozen 40-slot order")
    if int(summary.get("optimizer_updates", -1)) != 0 or int(summary.get("critic_calls", -1)) != 0 or int(summary.get("teacher_forwards", -1)) != 0:
        raise EvalError("Task98 DEV40 summary reports forbidden training/teacher activity")
    calls = int(summary.get("model_calls", -1))
    if not 0 <= calls <= MAX_MODEL_CALLS or calls != sum(int(row.get("target_model_generation_requests", -1)) for row in rows):
        raise EvalError("Task98 DEV40 generation request count is outside 0..320 or disagrees with trajectories")
    if any(float(row.get("reward", -1)) not in (0.0, 1.0) for row in rows):
        raise EvalError("Task98 DEV40 has a non-binary verifier reward")
    if int(summary.get("runtime_failure_count", -1)) != 0:
        raise EvalError("Task98 DEV40 summary reports runtime failures")
    return {"completed_trajectories": len(rows), "success_count": sum(int(row["reward"]) for row in rows),
            "success_rate": sum(int(row["reward"]) for row in rows) / MAX_SLOTS,
            "generation_requests": calls,
            "parser_failure_count": sum(int(row.get("parser_failure_count", 0)) for row in rows),
            "timeout_count": sum(int(row.get("timeout_count", 0)) for row in rows),
            "trajectory_ledger_sha256": sha256_file(trajectory_path),
            "assistant_outputs_sha256": sha256_file(output_path),
            "slot_results": rows}


def launch(*, eval_id: str, grpo_receipt_path: Path) -> dict[str, Any]:
    paths = _attempt_paths(eval_id)
    if not paths["preflight"].is_file() or not paths["manifest"].is_file():
        raise EvalError("Task98 DEV40 requires a persisted model-free preflight and frozen manifest")
    if any(paths[key].exists() or paths[key].is_symlink() for key in ("claim", "run", "receipt")):
        raise EvalError("Task98 DEV40 claim/output already exists; no retry or resume")
    preflight_sha = sha256_file(paths["preflight"])
    preflight_row = json.loads(paths["preflight"].read_text(encoding="utf-8"))
    receipt = json.loads(grpo_receipt_path.read_text(encoding="utf-8"))
    grpo_identity = validate_grpo_completion_receipt(receipt)
    final_model = grpo_identity["final_model_identity"]
    validate_evaluation_model_binding(
        model_role="TASK98_GRPO_FINAL", model_root=str(final_model["model_root"]),
        model_tree_sha256=str(final_model["model_tree_sha256"]),
        model_config_sha256=str(final_model["model_config_sha256"]),
        model_receipt_sha256=str(final_model["model_receipt_sha256"]),
        grpo_identity=grpo_identity,
    )
    if preflight_row.get("status") != "TASK98_DEV40_PREFLIGHT_PASS" or preflight_row.get("eval_id") != eval_id:
        raise EvalError("Task98 DEV40 persisted preflight status/identity mismatch")
    if preflight_row.get("grpo_receipt_sha256") != sha256_file(grpo_receipt_path):
        raise EvalError("Task98 DEV40 preflight is not bound to the exact GRPO completion receipt")
    manifest = json.loads(paths["manifest"].read_text(encoding="utf-8"))
    manifest_sha = sha256_file(paths["manifest"])
    if manifest_sha != preflight_row.get("task98_manifest_file_sha256"):
        raise EvalError("Task98 DEV40 frozen manifest file changed after preflight")
    core, runtime, cpu_report, prepared, heldout_rows = _prepare_inputs(Path(final_model["model_root"]))
    # Resolve all code modules and runtime identities before the claim. The
    # claim must be followed directly by the evaluator call, not imports or
    # other fallible setup.
    reference = _load_reference()
    harness = reference._load_harness()
    if prepared["model"] != preflight_row.get("model"):
        raise EvalError("Task98 final model identity changed after evaluator preflight")
    if prepared["task86_evaluator_reference_sha256"] != preflight_row.get("task86_evaluator_reference_sha256"):
        raise EvalError("Task98 evaluator reference changed after preflight")
    if manifest.get("entries") != prepared["entries"] or len(manifest.get("entries", [])) != MAX_SLOTS:
        raise EvalError("Task98 evaluator manifest no longer matches frozen Task86 DEV40 slots")
    target_fs = _target_fs(paths["root"])
    expected_fs = preflight_row.get("target_filesystem", {})
    if (target_fs.get("device_id"), target_fs.get("checked_parent")) != (expected_fs.get("device_id"), expected_fs.get("checked_parent")):
        raise EvalError("Task98 DEV40 output filesystem identity changed after preflight")
    resources = _resource_gate(paths["root"], harness)
    if resources["task98_target_filesystem"]["free_bytes"] < target_fs["required_bytes"]:
        raise EvalError("Task98 DEV40 live target disk no longer satisfies the reserved budget")
    # Resolve the full evaluator call contract before the claim. After the
    # durable claim is written, the next operation is the pinned inference
    # core; no imports, disk probes, adapter setup, or optional validation are
    # allowed between the one-shot boundary and run_base().
    claim = {
        "schema": "task98_dev40_eval_claim_v1", "status": "TASK98_DEV40_EVAL_CLAIM_CONSUMED",
        "eval_id": eval_id, "no_retry_or_resume": True,
        "preflight_sha256": preflight_sha,
        "manifest_sha256": manifest_sha,
        "grpo_receipt_sha256": sha256_file(grpo_receipt_path),
        "train_claim_sha256": receipt["training_claim_sha256"],
        "model": prepared["model"],
        "task86_dev40_manifest_sha256": prepared["source_dev40_manifest_sha256"],
        "task86_evaluator_reference_sha256": prepared["task98_evaluator_reference_sha256"],
        "n20_evaluator_core_sha256": prepared["n20_evaluator_core_sha256"],
        "evaluator_executor_sha256": sha256_file(Path(__file__).resolve()),
        "target_filesystem": target_fs, "resource_snapshot": resources,
        "maximum_trajectories": MAX_SLOTS, "maximum_generation_requests": MAX_MODEL_CALLS,
        "optimizer_updates": 0, "critic_calls": 0, "teacher_forwards": 0,
        "consumed_unix": time.time(),
    }
    core.RUN_DIR = paths["run"]
    core.PREFLIGHT_PATH = paths["preflight"]
    core.MODEL = Path(prepared["model"]["model_root"])
    core.CONDITION = "TASK98_EXPANDED_SFT_GRPO_FINAL"
    core.SUMMARY_STATUS = "TASK98_DEV40_EVAL_COMPLETE"
    core.EVALUATION_SCOPE = "TASK86_FROZEN_REPEATEDLY_OBSERVED_IN_POOL_DEV40_NOT_BLIND_OR_GENERALIZATION"
    core.EXPECTED_MANIFEST_SHA256 = DEV40_SHA256
    core.EXPECTED_PARQUET_SHA256 = harness.EXPECTED_TRAIN_PARQUET_SHA256
    core.EXPECTED_MODEL_CONFIG_SHA256 = prepared["model"]["config_sha256"]
    core.PARENT_TRAINING_UPDATES = 5
    core.CHECKPOINT_TREE_SHA256 = prepared["model"]["tree_sha256"]
    core.PARENT_TRAINING_EVIDENCE = {
        "model_lineage": "Task98 frozen M0 -> 48-trajectory Expanded SFT -> M2-prime merge -> frozen GRPO 5U",
        "training_claim_sha256": receipt["training_claim_sha256"],
        "grpo_receipt_sha256": sha256_file(grpo_receipt_path),
        "grpo_updates": 5, "training_rollouts": 80,
        "evaluation_optimizer_updates": 0,
    }
    core.DISK_GUARD_BYTES = DISK_GUARD
    core.VLLM_HF_OVERRIDES = VLLM_HF_OVERRIDES
    claim_raw = (json.dumps(claim, sort_keys=True, indent=2, ensure_ascii=False) + "\n").encode("utf-8")
    claim_sha = hashlib.sha256(claim_raw).hexdigest()
    core.EVALUATION_RUNTIME_EVIDENCE = {
        "task98_evaluator_executor_sha256": sha256_file(Path(__file__).resolve()),
        "task98_frozen_manifest_sha256": manifest_sha,
        "task86_source_dev40_manifest_sha256": prepared["source_dev40_manifest_sha256"],
        "task86_m3_evaluator_reference_sha256": prepared["task98_evaluator_reference_sha256"],
        "vllm_architecture_resolution": prepared["tokenizer_preflight"]["vllm_architecture_resolution"],
        "pinned_n20_evaluator_core_sha256": prepared["n20_evaluator_core_sha256"],
        "task98_grpo_receipt_sha256": sha256_file(grpo_receipt_path),
        "task98_eval_claim_sha256": claim_sha,
        "target_filesystem": target_fs,
        "free_bytes": target_fs["free_bytes"],
        "resource_snapshot_sha256": canonical_sha(resources),
        "runtime": runtime,
    }
    core.MAX_INPUT_TOKENS = prepared["limits"]["max_input_tokens"]
    core.MAX_GENERATE_TOKENS_PER_TURN = prepared["limits"]["max_generate_tokens_per_turn"]
    core.MAX_TURNS = prepared["limits"]["max_turns"]
    core.MAX_OUTPUT_CHARS = prepared["limits"]["max_output_chars"]
    core.MODEL_CALL_CEILING = MAX_MODEL_CALLS
    write_exclusive_json(paths["claim"], claim)
    try:
        core.run_base(manifest, prepared["entries"], heldout_rows,
                      {**preflight_row,
                       "free_bytes": resources["task98_target_filesystem"]["free_bytes"],
                       "evaluator_script_sha256": prepared["n20_evaluator_core_sha256"]})
        summary = json.loads((paths["run"] / "summary.json").read_text(encoding="utf-8"))
        verified = _validate_result(paths, prepared["entries"], summary)
        final_receipt = {
            "schema": "task98_dev40_eval_receipt_v1", "status": "TASK98_DEV40_EVAL_COMPLETE",
            "eval_id": eval_id, "claim_sha256": sha256_file(paths["claim"]),
            "preflight_sha256": preflight_sha, "manifest_sha256": manifest_sha,
            "grpo_receipt_sha256": sha256_file(grpo_receipt_path),
            "model": prepared["model"], "evaluator_executor_sha256": sha256_file(Path(__file__).resolve()),
            "task86_evaluator_reference_sha256": prepared["task98_evaluator_reference_sha256"],
            "n20_evaluator_core_sha256": prepared["n20_evaluator_core_sha256"],
            "task86_dev40_manifest_sha256": prepared["source_dev40_manifest_sha256"],
            "training_claim_sha256": receipt["training_claim_sha256"],
            "summary": summary, "verified_results": verified,
            "resource_snapshot_at_claim": resources,
            "optimizer_updates": 0, "critic_calls": 0, "teacher_forwards": 0,
            "created_unix": time.time(),
        }
        receipt_sha = write_exclusive_json(paths["receipt"], final_receipt)
        return {"status": final_receipt["status"], "receipt_path": str(paths["receipt"]),
                "receipt_sha256": receipt_sha, "completed_trajectories": MAX_SLOTS,
                "success_count": verified["success_count"], "success_rate": verified["success_rate"],
                "generation_requests": verified["generation_requests"],
                "parser_failure_count": verified["parser_failure_count"],
                "timeout_count": verified["timeout_count"], "claim_consumed": True}
    except BaseException as exc:
        # Never make a partial trajectory set look like a complete DEV result.
        # The claim stays consumed; the closeout records the untouched output.
        failure = {"schema": "task98_dev40_eval_failure_v1",
                   "status": "TASK98_DEV40_EVAL_FAILED_CLAIM_CONSUMED",
                   "eval_id": eval_id, "claim_sha256": sha256_file(paths["claim"]),
                   "preflight_sha256": preflight_sha, "exception_type": type(exc).__name__,
                   "exception": str(exc), "run_root_exists": paths["run"].exists(),
                   "completed_trajectories": sum(1 for line in (paths["run"] / "trajectories.jsonl").read_text(encoding="utf-8").splitlines() if line)
                   if (paths["run"] / "trajectories.jsonl").is_file() else 0,
                   "optimizer_updates": 0, "critic_calls": 0, "teacher_forwards": 0,
                   "created_unix": time.time()}
        try:
            write_exclusive_json(paths["root"] / "TASK98_DEV40_EVAL_FAILURE.json", failure)
        except FileExistsError:
            pass
        raise


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--mode", choices=("preflight", "launch"), required=True)
    parser.add_argument("--eval-id", choices=("eval-01", "eval-02"), required=True)
    parser.add_argument("--grpo-receipt", type=Path, required=True)
    args = parser.parse_args()
    result = preflight(eval_id=args.eval_id, grpo_receipt_path=args.grpo_receipt) if args.mode == "preflight" else launch(eval_id=args.eval_id, grpo_receipt_path=args.grpo_receipt)
    print(json.dumps(result, sort_keys=True, indent=2, ensure_ascii=False), flush=True)


if __name__ == "__main__":
    main()
