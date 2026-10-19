#!/usr/bin/env python3
"""Task92-only, single-claim adapter for the frozen Task86 40-slot DEV eval.

CPU modes validate/build attestations only. ``launch`` requires a reverse-
verified GitHub commit, a fresh CPU/resource preflight, and an empty one-shot
run path. It never trains and never retries after the claim is persisted.
"""
from __future__ import annotations

import argparse
import datetime as dt
import hashlib
import importlib.util
import json
import os
import re
import sys
import time
from pathlib import Path
from typing import Any


ROOT = Path("/mnt/data/ywj/task92_weight_interp_20261019")
MODEL = ROOT / "models/task92_interp_0p75m3_0p25m0"
BUILD_RECEIPT = ROOT / "status/TASK92_BUILD_RECEIPT.json"
BUILDER = ROOT / "build_weight_interp.py"
STATUS = ROOT / "status/task92_fixed_dev"
CPU_LOAD = STATUS / "TASK92_CPU_LOAD_PREFLIGHT.json"
PREFLIGHT = STATUS / "TASK92_PREFLIGHT.json"
RESOURCE_PREFLIGHT = STATUS / "TASK92_RESOURCE_PREFLIGHT.json"
RESOURCE_LAUNCH = STATUS / "TASK92_RESOURCE_BEFORE_CLAIM.json"
READY = STATUS / "TASK92_READY_TO_EVALUATE.json"
CLAIM = STATUS / "TASK92_EVAL_CLAIM.json"
RUN = ROOT / "runs/task92_interp_fixed_dev"

M0 = Path("/mnt/data/ywj/task83_sft_cpu_audit_20261017/cpu_impl/status/sft_candidate1_qwen3_8b_merged_seed17")
M3 = Path("/mnt/data/ywj/task86_sft_grpo_20261018/runs/grpo_sft_m2_seed17_raychildfix_20261018/exports/global_step_6/policy")
TASK86 = Path("/mnt/data/ywj/task86_sft_grpo_20261018")
HARNESS_PATH = TASK86 / "cpu_templatefix_m0m2_eval_25f732e/task86_paired_eval.py"
EXPECTED_HARNESS_SHA = "3807279904802829709846ed27d7f085ebf054f167e12ee86e018764e03e24f4"
FROZEN_MANIFEST = TASK86 / "manifests/task86_m0_m2_eval_manifest_v1.json"
MANIFEST_SHA = "abe54595a3d746c5e8259169257c68f11931ad0896c3a236348651ea8d5f96d4"
PARQUET_SHA = "bc060010aeefc86fb64609bcfaf927e63bffa7558fb3ce7dd6f6c5fb908161ff"
CORE_SHA = "bc0c990c4da9c7eeb97e2ebcbacba3760f8555180281b4ab3cb47764ad9bb272"
M0_TREE_SHA = "54d03d8193142a59c7ca05cc15cf504d64bd64d52583ebb340871bb4675e43db"
M3_TREE_SHA = "e80c0fcbcefb56170c962000354fd505bd59c820b58c3ebe1ee962469ba604ab"
BUILDER_SHA = "4ab5ec9d6199bd8fc402ad4d18932b6ae486fc40ec15fa370aa97670898ea807"
RECEIPT_SHA = "eaac2ad4248f957d4c4a71f081f65d3743730394ead5fa0efd4d589bda2c31f9"
OUTPUT_TREE_SHA = "da677cc2d57d1a119a94fce40c83a2021a1f4db35ab1bbf1806d0a4edb271db0"
EXPECTED_KEYS = 399
EXPECTED_NUMEL = 8_190_735_360
MAX_TRAJECTORIES = 40
MAX_CALLS = 320
RESERVATION = 128 * 1024**3
GUARD = 64 * 1024**3
RAM_MIN = 128 * 1024**3
DISPATCH_DEADLINE_UTC = dt.datetime(2026, 10, 19, 18, 0, tzinfo=dt.timezone.utc)


class GateError(RuntimeError):
    pass


def sha_file(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for block in iter(lambda: f.read(4 * 1024 * 1024), b""):
            h.update(block)
    return h.hexdigest()


def canonical_sha(obj: Any) -> str:
    raw = json.dumps(obj, sort_keys=True, separators=(",", ":"), ensure_ascii=False).encode()
    return hashlib.sha256(raw).hexdigest()


def write_exclusive(path: Path, obj: dict[str, Any]) -> str:
    path.parent.mkdir(parents=True, exist_ok=True)
    raw = (json.dumps(obj, sort_keys=True, indent=2, ensure_ascii=False) + "\n").encode()
    fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
    try:
        with os.fdopen(fd, "wb", closefd=False) as f:
            f.write(raw); f.flush(); os.fsync(f.fileno())
    finally:
        os.close(fd)
    dfd = os.open(path.parent, os.O_RDONLY | getattr(os, "O_DIRECTORY", 0))
    try:
        os.fsync(dfd)
    finally:
        os.close(dfd)
    return hashlib.sha256(raw).hexdigest()


def load_module(path: Path, name: str):
    spec = importlib.util.spec_from_file_location(name, path)
    if spec is None or spec.loader is None:
        raise GateError(f"cannot import {path}")
    module = importlib.util.module_from_spec(spec)
    sys.modules[name] = module
    spec.loader.exec_module(module)
    return module


def expected_grid(task_ids: list[str]) -> list[tuple[str, int, int]]:
    if len(task_ids) != 10 or len(set(task_ids)) != 10:
        raise GateError("frozen Task86 split must contain ten unique task IDs")
    return [(task, seed, slot) for task in task_ids for seed, slot in ((311, 0), (311, 1), (313, 0), (313, 1))]


def validate_grid(entries: list[dict[str, Any]], task_ids: list[str]) -> None:
    observed = [(str(x.get("task_id", "")), int(x.get("eval_seed", x.get("seed", -1))), int(x.get("eval_slot", x.get("slot", -1)))) for x in entries]
    orders = [int(x.get("order", -1)) for x in entries]
    if len(entries) != 40 or orders != list(range(40)) or observed != expected_grid(task_ids):
        raise GateError("evaluation entries differ from frozen Task86 task/seed/slot order")


def check_fresh(*, allow_cpu_load: bool = False, require_preflight: bool = False) -> None:
    if RUN.exists() or RUN.is_symlink() or CLAIM.exists() or CLAIM.is_symlink():
        raise GateError("Task92 run/claim exists; no retry or resume")
    for path in (ROOT, STATUS if STATUS.exists() else ROOT / "status", ROOT / "runs", RUN.parent):
        if path.exists() and path.is_symlink():
            raise GateError(f"Task92 output path component is a symlink: {path}")
    if allow_cpu_load and any(p.exists() or p.is_symlink() for p in (PREFLIGHT, RESOURCE_PREFLIGHT, RESOURCE_LAUNCH, READY)):
        raise GateError("Task92 CPU-load phase found preflight/launch evidence already present")
    if require_preflight:
        if not all(p.is_file() for p in (CPU_LOAD, PREFLIGHT, RESOURCE_PREFLIGHT, READY)):
            raise GateError("fresh Task92 CPU-load and preflight attestations are required")
        if RESOURCE_LAUNCH.exists():
            raise GateError("pre-claim resource attestation already exists; one-shot launch boundary consumed")
    elif not allow_cpu_load and any(p.exists() or p.is_symlink() for p in (PREFLIGHT, RESOURCE_PREFLIGHT, RESOURCE_LAUNCH, READY)):
        raise GateError("Task92 preflight evidence already exists; refusing overwrite/repeat")


def _imports_and_data():
    if sha_file(HARNESS_PATH) != EXPECTED_HARNESS_SHA:
        raise GateError("frozen Task86 harness SHA mismatch")
    harness = load_module(HARNESS_PATH, "task92_frozen_task86_harness")
    core, runtime, base_report, built_manifest = harness._prepare_runtime_and_probe(run_probe=False)
    if sha_file(FROZEN_MANIFEST) != MANIFEST_SHA:
        raise GateError("frozen Task86 evaluation manifest SHA mismatch")
    manifest = json.loads(FROZEN_MANIFEST.read_text())
    if built_manifest != manifest:
        raise GateError("rebuilt frozen evaluation manifest differs from sealed Task86 bytes")
    split, _, rows, _ = harness._load_rows_and_manifests()
    entries = manifest.get("entries", [])
    heldout = split.get("heldout_eval_task_ids", [])
    harness.validate_task86_schedule(heldout, split.get("eval_rollout_manifest", []))
    validate_grid(entries, heldout)
    if int(base_report.get("sif_files_verified", -1)) != 10:
        raise GateError("unexpected Task86 SIF verification count")
    return harness, core, runtime, manifest, split, rows


def _file_inventory(root: Path) -> tuple[list[dict[str, Any]], int, str]:
    if root.is_symlink() or not root.is_dir():
        raise GateError(f"model root is absent/indirect: {root}")
    rows = []
    total = 0
    for p in sorted(root.iterdir()):
        if p.is_symlink() or not p.is_file():
            raise GateError(f"model root contains non-regular entry: {p}")
        size = p.stat().st_size; total += size
        rows.append({"path": p.name, "size_bytes": size, "sha256": sha_file(p)})
    digest = hashlib.sha256(json.dumps(rows, sort_keys=True, separators=(",", ":"), ensure_ascii=False).encode()).hexdigest()
    return rows, total, digest


def _model_and_tokenizer_gates(harness, split, rows) -> dict[str, Any]:
    if sha_file(BUILDER) != BUILDER_SHA or sha_file(BUILD_RECEIPT) != RECEIPT_SHA:
        raise GateError("Task92 builder or immutable build receipt SHA changed")
    receipt = json.loads(BUILD_RECEIPT.read_text())
    if receipt.get("status") != "BUILD_PASS_CPU_ONLY_NO_MODEL_FORWARD" or receipt.get("output_tree_sha256") != OUTPUT_TREE_SHA:
        raise GateError("Task92 interpolation build receipt is not the expected PASS")
    if (receipt.get("tensor_count"), receipt.get("total_numel"), receipt.get("weights_written_as_fp32")) != (EXPECTED_KEYS, EXPECTED_NUMEL, True):
        raise GateError("Task92 tensor inventory does not match frozen 399-key model")
    if receipt.get("bf16_changed_elements_vs_m3", 0) <= 0 or receipt.get("model_forward_calls") != 0 or receipt.get("optimizer_updates") != 0 or receipt.get("generation_calls") != 0:
        raise GateError("candidate BF16 delta or no-training counter gate failed")
    pf = harness.task86_pf
    m0_rows, _, m0_sha = pf.receipt_tree_inventory(M0)
    m3_rows, _, m3_sha = pf.task86_merged_tree_inventory(M3)
    if m0_sha != M0_TREE_SHA or m3_sha != M3_TREE_SHA:
        raise GateError("M0/M3 frozen source tree SHA mismatch")
    cand_rows, cand_bytes, cand_sha = _file_inventory(MODEL)
    if cand_sha != OUTPUT_TREE_SHA or cand_sha != receipt["output_tree_sha256"]:
        raise GateError("candidate output tree differs from build receipt")
    if len(cand_rows) != 17 or cand_bytes != receipt.get("output_bytes"):
        raise GateError("candidate export file count/byte size mismatch")
    config = json.loads((MODEL / "config.json").read_text())
    if config.get("model_type") != "qwen3" or config.get("architectures") != ["Qwen3ForCausalLM"]:
        raise GateError("candidate is not normalized to native Qwen3 architecture")

    from transformers import AutoTokenizer, AutoConfig
    from formal_v22_stage0a_action_format import ModeAwareTokenizer
    tok_m3 = AutoTokenizer.from_pretrained(str(M3), local_files_only=True, use_fast=True, trust_remote_code=False)
    tok_out = AutoTokenizer.from_pretrained(str(MODEL), local_files_only=True, use_fast=True, trust_remote_code=False)
    tok_m3.padding_side = tok_out.padding_side = "left"
    wrapped_m3 = ModeAwareTokenizer(tok_m3, "current_thinking")
    wrapped_out = ModeAwareTokenizer(tok_out, "current_thinking")
    token_files = ("tokenizer.json", "tokenizer_config.json", "chat_template.jinja", "special_tokens_map.json", "added_tokens.json", "vocab.json", "merges.txt", "generation_config.json")
    token_hashes = {name: sha_file(MODEL / name) for name in token_files}
    if any(token_hashes[name] != sha_file(M3 / name) for name in token_files):
        raise GateError("candidate tokenizer/template/generation assets differ from M3")
    prompt_lengths = {}
    for task in split["heldout_eval_task_ids"]:
        prompt = rows[task]["prompt"]
        a = wrapped_m3.apply_chat_template(prompt, add_generation_prompt=False, tokenize=True)
        b = wrapped_out.apply_chat_template(prompt, add_generation_prompt=False, tokenize=True)
        if a != b or not a or len(a) > 36_608:
            raise GateError(f"candidate/M3 rendered prompt IDs mismatch or exceed budget: {task}")
        prompt_lengths[task] = len(a)
    from vllm.model_executor.models import ModelRegistry
    resolved_config = AutoConfig.from_pretrained(str(MODEL), local_files_only=True, trust_remote_code=False)
    _, resolved_arch = ModelRegistry.inspect_model_cls(resolved_config.architectures)
    if resolved_arch != "Qwen3ForCausalLM":
        raise GateError(f"native vLLM architecture resolution differs: {resolved_arch}")
    import torch
    if torch.cuda.is_initialized():
        raise GateError("Task92 CPU preflight unexpectedly initialized CUDA")
    return {
        "m0_tree_sha256": m0_sha, "m0_files": len(m0_rows),
        "m3_tree_sha256": m3_sha, "m3_files": len(m3_rows),
        "candidate_tree_sha256": cand_sha, "candidate_config_sha256": sha_file(MODEL / "config.json"),
        "candidate_files": len(cand_rows), "candidate_bytes": cand_bytes,
        "tensor_count": EXPECTED_KEYS, "total_numel": EXPECTED_NUMEL,
        "bf16_changed_elements_vs_m3": receipt["bf16_changed_elements_vs_m3"],
        "bf16_changed_fraction_vs_m3": receipt["bf16_changed_fraction_vs_m3"],
        "bf16_changed_tensors_vs_m3": receipt["bf16_changed_tensors_vs_m3"],
        "tokenizer_asset_sha256": token_hashes, "prompt_ids_equal_m3": True,
        "prompt_task_count": len(prompt_lengths), "prompt_lengths": prompt_lengths,
        "vllm_native_architecture": resolved_arch, "cuda_initialized": False,
    }


def cpu_load_mode() -> None:
    check_fresh(allow_cpu_load=True)
    if CPU_LOAD.exists() or CPU_LOAD.is_symlink():
        raise GateError("CPU structural load receipt exists; no repeat/overwrite")
    import torch
    from transformers import AutoModelForCausalLM
    before = torch.cuda.is_initialized()
    model, info = AutoModelForCausalLM.from_pretrained(
        str(MODEL), local_files_only=True, trust_remote_code=False,
        torch_dtype=torch.float32, low_cpu_mem_usage=True, output_loading_info=True,
    )
    params = sum(p.numel() for p in model.parameters())
    if (model.config.model_type, len(model.model.layers), params) != ("qwen3", 36, EXPECTED_NUMEL):
        raise GateError("CPU structural model identity mismatch")
    bad = {k: info.get(k) for k in ("missing_keys", "unexpected_keys", "mismatched_keys", "error_msgs") if info.get(k)}
    if bad or any(p.device.type != "cpu" for p in model.parameters()) or before or torch.cuda.is_initialized():
        raise GateError(f"CPU structural loading gate failed: {bad}")
    if not CPU_LOAD.parent.exists():
        CPU_LOAD.parent.mkdir(parents=True, exist_ok=True)
    receipt = {
        "status": "TASK92_CPU_STRUCTURAL_LOAD_PASS",
        "model_path": str(MODEL), "model_tree_sha256": OUTPUT_TREE_SHA,
        "model_config_sha256": sha_file(MODEL / "config.json"),
        "model_type": model.config.model_type, "layers": len(model.model.layers),
        "parameters": params, "device": "cpu", "loading_info": info,
        "forward_calls": 0, "generation_calls": 0, "optimizer_updates": 0,
        "cuda_initialized_before_after": [before, torch.cuda.is_initialized()],
        "timestamp_unix": time.time(),
    }
    write_exclusive(CPU_LOAD, receipt)
    del model
    print(json.dumps({"status": receipt["status"], "parameters": params, "cuda_initialized": False}, indent=2), flush=True)


def preflight_mode(github_commit: str) -> None:
    check_fresh()
    if not re.fullmatch(r"[0-9a-f]{40}", github_commit):
        raise GateError("preflight requires the exact reverse-verified GitHub source commit SHA")
    if not CPU_LOAD.is_file() or sha_file(BUILD_RECEIPT) != RECEIPT_SHA:
        raise GateError("Task92 build receipt and CPU structural load must PASS first")
    harness, core, runtime, manifest, split, rows = _imports_and_data()
    model = _model_and_tokenizer_gates(harness, split, rows)
    resource = harness._resource_snapshot()
    if resource["disk_free_bytes"] < RESERVATION + GUARD or resource["ram_available_bytes"] < RAM_MIN:
        raise GateError("Task92 fresh disk/RAM resource gate failed")
    import torch
    if torch.cuda.is_initialized():
        raise GateError("CPU preflight initialized CUDA")
    preflight = {
        "status": "TASK92_CPU_AND_RESOURCE_PREFLIGHT_PASS_NO_MODEL_CALL",
        "task": "Task92 fixed 0.75*M3 + 0.25*M0 weight interpolation DEV evaluation",
        "github_source_commit": github_commit,
        "source_models": {"M0_tree_sha256": M0_TREE_SHA, "M3_tree_sha256": M3_TREE_SHA},
        "model": model,
        "build_receipt_sha256": sha_file(BUILD_RECEIPT),
        "cpu_load_receipt_sha256": sha_file(CPU_LOAD),
        "builder_sha256": sha_file(BUILDER), "task92_evaluator_sha256": sha_file(Path(__file__).resolve()),
        "task86_harness_sha256": sha_file(HARNESS_PATH), "n20_core_sha256": CORE_SHA,
        "evaluation_manifest_sha256": MANIFEST_SHA, "parquet_sha256": PARQUET_SHA,
        "runtime": runtime, "resource_snapshot_sha256": canonical_sha(resource),
        "resource": resource, "trajectory_target": 40, "generation_request_ceiling": MAX_CALLS,
        "optimizer_updates": 0, "critic_calls": 0, "teacher_forwards": 0,
        "blind_evaluations": 0, "cuda_initialized": False,
        "model_loads_in_preflight": 0, "model_calls": 0,
        "scope": "repeatedly observed Task86 DEV pool; not blind or independent generalization",
        "created_unix": time.time(),
    }
    write_exclusive(RESOURCE_PREFLIGHT, resource)
    preflight["resource_snapshot_file_sha256"] = sha_file(RESOURCE_PREFLIGHT)
    preflight["preflight_static_sha256"] = canonical_sha({k:v for k,v in preflight.items() if k != "created_unix"})
    write_exclusive(PREFLIGHT, preflight)
    write_exclusive(READY, {"status":"READY_TO_EVALUATE","github_source_commit":github_commit,"preflight_sha256":sha_file(PREFLIGHT),"task92_evaluator_sha256":sha_file(Path(__file__).resolve()),"claim_absent":True,"run_root_absent":True,"model_calls":0,"optimizer_updates":0,"timestamp_unix":time.time()})
    print(json.dumps({"status":preflight["status"],"model_tree_sha256":model["candidate_tree_sha256"],"free_bytes":resource["disk_free_bytes"],"projected_after_reservation_bytes":resource["disk_free_bytes"]-RESERVATION,"gpu_count":len(resource["gpus"]),"model_calls":0,"optimizer_updates":0},indent=2),flush=True)


def launch_mode(github_commit: str) -> None:
    check_fresh(require_preflight=True)
    if not re.fullmatch(r"[0-9a-f]{40}", github_commit):
        raise GateError("launch requires the exact reverse-verified 40-hex GitHub commit SHA")
    if dt.datetime.now(dt.timezone.utc) >= DISPATCH_DEADLINE_UTC:
        raise GateError("Task92 GPU dispatch deadline has passed; no claim")
    recorded = json.loads(PREFLIGHT.read_text())
    stored_resource = json.loads(RESOURCE_PREFLIGHT.read_text())
    ready = json.loads(READY.read_text())
    if recorded.get("status") != "TASK92_CPU_AND_RESOURCE_PREFLIGHT_PASS_NO_MODEL_CALL" or ready.get("status") != "READY_TO_EVALUATE":
        raise GateError("Task92 sealed preflight status failed")
    if ready.get("preflight_sha256") != sha_file(PREFLIGHT) or ready.get("task92_evaluator_sha256") != sha_file(Path(__file__).resolve()):
        raise GateError("Task92 READY attestation does not bind the current preflight/source")
    if ready.get("github_source_commit") != github_commit:
        raise GateError("READY attestation is bound to another GitHub commit")
    if recorded.get("github_source_commit") != github_commit:
        raise GateError("launch commit differs from the source commit bound by CPU preflight")
    if canonical_sha(stored_resource) != recorded.get("resource_snapshot_sha256"):
        raise GateError("Task92 resource preflight checksum mismatch")
    harness, core, runtime, manifest, split, rows = _imports_and_data()
    model = _model_and_tokenizer_gates(harness, split, rows)
    fresh_resource = harness._resource_snapshot()
    if fresh_resource["disk_free_bytes"] < RESERVATION + GUARD or fresh_resource["ram_available_bytes"] < RAM_MIN:
        raise GateError("fresh Task92 launch resource gate failed")
    if recorded.get("task92_evaluator_sha256") != sha_file(Path(__file__).resolve()):
        raise GateError("Task92 evaluator source changed since preflight")
    if recorded.get("model") != model or recorded.get("runtime") != runtime:
        raise GateError("candidate/model/runtime identity changed since preflight")
    if recorded.get("evaluation_manifest_sha256") != MANIFEST_SHA or sha_file(FROZEN_MANIFEST) != MANIFEST_SHA:
        raise GateError("frozen evaluation manifest changed since preflight")
    if RUN.exists() or CLAIM.exists() or RESOURCE_LAUNCH.exists():
        raise GateError("Task92 launch path is no longer fresh; no retry")

    entries = manifest["entries"]
    heldout = {task: rows[task] for task in split["heldout_eval_task_ids"]}
    model_identity = {"path":str(MODEL),"tree_sha256":OUTPUT_TREE_SHA,"config_sha256":sha_file(MODEL/"config.json"),"formula":"FP32(0.75*M3 + 0.25*M0)","m0_tree_sha256":M0_TREE_SHA,"m3_tree_sha256":M3_TREE_SHA}
    core.MODEL = MODEL
    core.RUN_DIR = RUN
    core.PREFLIGHT_PATH = PREFLIGHT
    core.CONDITION = "TASK92_M3_CENTERED_075_M3_025_M0_WEIGHT_INTERPOLATION"
    core.SUMMARY_STATUS = "TASK92_FIXED_DEV_EVAL_COMPLETE"
    core.EVALUATION_SCOPE = "repeatedly observed Task86 DEV pool; not blind or independent generalization"
    core.PARENT_TRAINING_UPDATES = 22
    core.CHECKPOINT_TREE_SHA256 = OUTPUT_TREE_SHA
    core.PARENT_TRAINING_EVIDENCE = {"M3_lineage":"Task86 M0->Terminal SFT 17 updates->GRPO 5 updates","M0_lineage":"Task83 merged-SFT initializer","task92_operation":"fixed parameter interpolation only; no new updates"}
    core.EXPECTED_MANIFEST_SHA256 = MANIFEST_SHA
    core.EXPECTED_PARQUET_SHA256 = PARQUET_SHA
    core.EXPECTED_MODEL_CONFIG_SHA256 = model_identity["config_sha256"]
    core.DISK_GUARD_BYTES = GUARD
    core.VLLM_HF_OVERRIDES = {}
    core.MAX_INPUT_TOKENS = 36_608
    core.MAX_GENERATE_TOKENS_PER_TURN = 4_096
    core.MAX_TURNS = 8
    core.MAX_OUTPUT_CHARS = 20_000
    core.MODEL_CALL_CEILING = MAX_CALLS
    runtime_evidence = {"task92_evaluator_sha256":sha_file(Path(__file__).resolve()),"github_source_commit":github_commit,"task86_harness_sha256":EXPECTED_HARNESS_SHA,"n20_core_sha256":CORE_SHA,"manifest_sha256":MANIFEST_SHA,"runtime":runtime,"resource_snapshot_sha256":canonical_sha(fresh_resource),"optimizer_updates":0,"critic_calls":0,"teacher_forwards":0}
    core.EVALUATION_RUNTIME_EVIDENCE = runtime_evidence
    core.PREFLIGHT_PATH = PREFLIGHT
    # The pinned core compares its persisted preflight against this dictionary,
    # excluding only volatile free_bytes and the evaluator-script field.
    preflight_for_core = dict(recorded)
    preflight_for_core["free_bytes"] = fresh_resource["disk_free_bytes"]
    preflight_for_core["evaluator_script_sha256"] = CORE_SHA

    resource_launch_sha = write_exclusive(RESOURCE_LAUNCH, fresh_resource)
    claim = {
        "status":"TASK92_EVAL_CLAIM_CONSUMED_NO_RETRY_OR_RESUME",
        "authorization":"Back2p/RLSD-Terminal Issue #7; conditional single fixed-DEV evaluation",
        "github_source_commit":github_commit,
        "evaluator_sha256":sha_file(Path(__file__).resolve()),
        "preflight_sha256":sha_file(PREFLIGHT),
        "resource_snapshot_sha256":canonical_sha(fresh_resource),
        "resource_snapshot_file_sha256":resource_launch_sha,
        "manifest_sha256":MANIFEST_SHA,"model":model_identity,
        "trajectory_target":40,"max_generation_requests":320,
        "optimizer_updates":0,"critic_calls":0,"teacher_forwards":0,
        "no_retry_or_resume":True,"consumed_unix":time.time(),
    }
    claim_sha = write_exclusive(CLAIM, claim)
    runtime_evidence["claim_sha256"] = claim_sha
    # Claim is the final persistent operation before entering the pinned evaluator.
    core.run_base(manifest, entries, heldout, preflight_for_core)
    summary = json.loads((RUN / "summary.json").read_text())
    if summary.get("status") != core.SUMMARY_STATUS or summary.get("completed_trajectories") != 40 or int(summary.get("model_calls", -1)) > MAX_CALLS:
        raise GateError("Task92 evaluation did not satisfy the exact 40-trajectory/320-call ceiling")
    final = {
        "status":"TASK92_FIXED_DEV_EVAL_COMPLETE","model":model_identity,
        "manifest_sha256":MANIFEST_SHA,"claim_sha256":claim_sha,
        "completed_trajectories":summary["completed_trajectories"],
        "success_count":summary.get("success_count"),"success_rate":summary.get("success_rate"),
        "model_calls":summary.get("model_calls"),"parser_failures":summary.get("parser_failure_count"),
        "timeouts":summary.get("timeout_count"),"optimizer_updates":0,"critic_calls":0,"teacher_forwards":0,
        "M0_reference":"20/40","M3_reference":"24/40","scope":"repeatedly observed Task86 DEV; not blind/generalization/RLSD evidence",
    }
    write_exclusive(STATUS / "TASK92_FIXED_DEV_RESULT.json", final)
    print(json.dumps(final, sort_keys=True, indent=2), flush=True)


def main() -> None:
    p = argparse.ArgumentParser()
    p.add_argument("--mode", choices=("cpu-load", "preflight", "launch"), required=True)
    p.add_argument("--github-commit")
    a = p.parse_args()
    if a.mode == "cpu-load": cpu_load_mode()
    elif a.mode == "preflight":
        if not a.github_commit: raise GateError("--github-commit is required for preflight")
        preflight_mode(a.github_commit)
    else:
        if not a.github_commit: raise GateError("--github-commit is required for launch")
        launch_mode(a.github_commit)


if __name__ == "__main__":
    try:
        main()
    except Exception as exc:
        print(json.dumps({"status":"TASK92_FAIL_CLOSED","error_type":type(exc).__name__,"error":str(exc)},sort_keys=True),file=sys.stderr,flush=True)
        raise
