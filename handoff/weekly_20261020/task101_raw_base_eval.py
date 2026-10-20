#!/usr/bin/env python3
"""One-shot raw Qwen3-8B evaluation using the frozen Task86 DEV40 core.

This adapter contains no model-training path. It validates the original model,
the exact Task86 manifest/runtime, tokenization, and live resources before it
durably creates one claim. Any post-claim failure is terminal; never rerun.
"""

from __future__ import annotations

import hashlib
import importlib.util
import json
import os
import sys
import time
from pathlib import Path
from typing import Any


TASK86_ROOT = Path("/mnt/data/ywj/task86_sft_grpo_20261018")
TASK86_HARNESS = TASK86_ROOT / "cpu_templatefix_m0m2_eval_25f732e/task86_paired_eval.py"
TASK86_HARNESS_SHA256 = "3807279904802829709846ed27d7f085ebf054f167e12ee86e018764e03e24f4"
TASK86_STATUS_SOURCE = TASK86_ROOT / "status/task86_m0_m2_eval_v1"
TASK86_MANIFEST = TASK86_ROOT / "manifests/task86_m0_m2_eval_manifest_v1.json"
TASK86_MANIFEST_SHA256 = "abe54595a3d746c5e8259169257c68f11931ad0896c3a236348651ea8d5f96d4"
TASK86_SPLIT_SHA256 = "b529ca5322cff1e7c7dfebf78075ab2a04cb4cc6e5efb953e5a7ec736d8a9b7e"
TASK86_PARQUET_SHA256 = "bc060010aeefc86fb64609bcfaf927e63bffa7558fb3ce7dd6f6c5fb908161ff"
TASK86_CORE_SHA256 = "bc0c990c4da9c7eeb97e2ebcbacba3760f8555180281b4ab3cb47764ad9bb272"

TASK83_STATUS = Path("/mnt/data/ywj/task83_sft_cpu_audit_20261017/cpu_impl/status")
TASK83_AUTH = TASK83_STATUS / "TASK83_SFT_AUTH.json"
TASK83_AUTH_SHA256 = "46537f7b80e455863ccfa4b9c1d5ea4ee18d2e2a967858c49b84d216ccf932ee"
TASK83_CLAIM = TASK83_STATUS / "TASK83_SFT_CLAIM.json"
TASK83_CLAIM_SHA256 = "0aa7cf04f76f8f8ff4b970bcd60134d1f804b6a6b480b9b44477a1d5c3800249"
TASK83_LAUNCH = TASK83_STATUS / "TASK83_SFT_LAUNCH_RECEIPT.json"
TASK83_LAUNCH_SHA256 = "9083e5d6874b9b5fbe264e0e2395dadf1ca18076050da3c31a90e22c06f126a4"
TASK83_BASE_PREFLIGHT = TASK83_STATUS / "model_free_eos_preflight_v2.json"
TASK83_BASE_PREFLIGHT_SHA256 = "5a518c96ca622ccf3be8ec3435812e0008a6df515f5deca4341f7b894138a4b9"

RAW_MODEL_ROOT = Path("/mnt/data/ywj/seta_reproduction_20260826/models/Qwen3-8B")
RAW_HF_REPO = "Qwen/Qwen3-8B"
RAW_HF_REVISION = "b968826d9c46dd6066d109eabc6255188de91218"
RAW_PAYLOAD_SHA256 = "cae49fa86b080451b37869489e3d0df9ec694140746818afe7df02b62fd98535"
RAW_CONFIG_SHA256 = "f7c4eadfbbf522470667b797a3c89be2524832d2d599797248dc304fff447c30"
RAW_TEMPLATE_SHA256 = "a55ee1b1660128b7098723e0abcd92caa0788061051c62d51cbe87d9cf1974d8"
RAW_EXCLUDED_CACHE_FILE = f".cache/huggingface/trees/{RAW_HF_REVISION}.json"

TASK101_ROOT = Path("/mnt/data/ywj/task101_raw_base_dev40_20261020")
STATUS_ROOT = TASK101_ROOT / "status"
RUN_ROOT = TASK101_ROOT / "runs/RAW_BASE"
PREFLIGHT_PATH = STATUS_ROOT / "RAW_BASE_PREFLIGHT.json"
RESOURCE_PATH = STATUS_ROOT / "RAW_BASE_RESOURCE_GATE.json"
MODEL_IDENTITY_PATH = STATUS_ROOT / "RAW_MODEL_IDENTITY.json"
CLAIM_PATH = STATUS_ROOT / "RAW_BASE_EVAL_CLAIM.json"
RUN_STARTED_PATH = RUN_ROOT / "RUN_STARTED.json"

RAW_CONDITION = "TASK101_RAW_QWEN3_BASE_UNMODIFIED"
RAW_SUMMARY_STATUS = "TASK101_RAW_BASE_EVAL_COMPLETE"
AUTHORIZATION = "Back2p/RLSD-Terminal#20; user-authorized single raw BASE DEV40 evaluation"


class GateError(RuntimeError):
    pass


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for block in iter(lambda: stream.read(4 * 1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest()


def canonical_sha(value: Any) -> str:
    data = json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=False).encode("utf-8")
    return hashlib.sha256(data).hexdigest()


def write_exclusive_json(path: Path, payload: dict[str, Any]) -> str:
    path.parent.mkdir(parents=True, exist_ok=True)
    data = (json.dumps(payload, sort_keys=True, indent=2, ensure_ascii=False) + "\n").encode("utf-8")
    fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
    try:
        with os.fdopen(fd, "wb", closefd=False) as stream:
            stream.write(data)
            stream.flush()
            os.fsync(stream.fileno())
    finally:
        os.close(fd)
    dir_fd = os.open(path.parent, os.O_RDONLY)
    try:
        os.fsync(dir_fd)
    finally:
        os.close(dir_fd)
    return hashlib.sha256(data).hexdigest()


def write_exclusive_bytes(path: Path, data: bytes) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
    try:
        with os.fdopen(fd, "wb", closefd=False) as stream:
            stream.write(data)
            stream.flush()
            os.fsync(stream.fileno())
    finally:
        os.close(fd)
    dir_fd = os.open(path.parent, os.O_RDONLY)
    try:
        os.fsync(dir_fd)
    finally:
        os.close(dir_fd)


def load_frozen_harness():
    if sha256_file(TASK86_HARNESS) != TASK86_HARNESS_SHA256:
        raise GateError("frozen Task86 evaluator harness SHA256 mismatch")
    spec = importlib.util.spec_from_file_location("task86_frozen_paired_eval", TASK86_HARNESS)
    if spec is None or spec.loader is None:
        raise GateError("cannot load frozen Task86 evaluator harness")
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module
    spec.loader.exec_module(module)
    return module


def copy_frozen_cpu_attestations() -> None:
    """Copy existing model-free attestations byte-for-byte into the new status root."""
    STATUS_ROOT.mkdir(parents=True, exist_ok=False)
    for name in ("CPU_PREFLIGHT.json", "MODEL_FREE_VERIFIER_PROBE.json"):
        source = TASK86_STATUS_SOURCE / name
        if not source.is_file():
            raise GateError(f"frozen Task86 CPU attestation is missing: {source}")
        write_exclusive_bytes(STATUS_ROOT / name, source.read_bytes())


def verify_raw_payload() -> dict[str, Any]:
    if sha256_file(TASK83_AUTH) != TASK83_AUTH_SHA256:
        raise GateError("frozen Task83 raw-model SFT authorization hash mismatch")
    if sha256_file(TASK83_CLAIM) != TASK83_CLAIM_SHA256:
        raise GateError("frozen Task83 base-training claim hash mismatch")
    if sha256_file(TASK83_LAUNCH) != TASK83_LAUNCH_SHA256:
        raise GateError("frozen Task83 base-training launch receipt hash mismatch")
    if sha256_file(TASK83_BASE_PREFLIGHT) != TASK83_BASE_PREFLIGHT_SHA256:
        raise GateError("frozen Task83 base-model preflight hash mismatch")

    auth = json.loads(TASK83_AUTH.read_text(encoding="utf-8"))
    claim = json.loads(TASK83_CLAIM.read_text(encoding="utf-8"))
    launch = json.loads(TASK83_LAUNCH.read_text(encoding="utf-8"))
    preflight = json.loads(TASK83_BASE_PREFLIGHT.read_text(encoding="utf-8"))
    if auth.get("model_path") != str(RAW_MODEL_ROOT):
        raise GateError("Task83 authorization does not bind the expected original Qwen3-8B path")
    if auth.get("model_hash_contract_id") != "task83_model_payload_sha256_exclude_one_frozen_hf_tree_cache_metadata_v1":
        raise GateError("unexpected frozen raw-model hash contract")
    if auth.get("model_payload_sha256") != RAW_PAYLOAD_SHA256 or preflight.get("model_payload_sha256") != RAW_PAYLOAD_SHA256:
        raise GateError("frozen raw model payload digest mismatch")
    if auth.get("preflight_attestation_sha256") != TASK83_BASE_PREFLIGHT_SHA256:
        raise GateError("Task83 authorization does not bind the frozen base preflight")
    if claim.get("authorization_sha256") != TASK83_AUTH_SHA256 or launch.get("authorization_sha256") != TASK83_AUTH_SHA256:
        raise GateError("Task83 raw-model authorization chain is inconsistent")
    if launch.get("claim_sha256") != TASK83_CLAIM_SHA256:
        raise GateError("Task83 base launch receipt does not bind its claim")
    if claim.get("status") != "TASK83_SFT_ONE_SHOT_CLAIMED" or claim.get("retry_allowed") is not False or claim.get("resume_allowed") is not False:
        raise GateError("Task83 base identity source is not a frozen one-shot record")

    if RAW_MODEL_ROOT.is_symlink() or not RAW_MODEL_ROOT.is_dir() or RAW_MODEL_ROOT.resolve(strict=True) != RAW_MODEL_ROOT:
        raise GateError("raw model root is absent, indirect, or not a real directory")
    records = preflight.get("model_payload_files")
    if not isinstance(records, list) or len(records) != 32:
        raise GateError("frozen raw model file inventory is missing or has the wrong size")
    by_path = {str(row.get("path", "")): row for row in records}
    if len(by_path) != 32 or any(not key or key.startswith("/") or ".." in Path(key).parts for key in by_path):
        raise GateError("frozen raw model inventory has duplicate or unsafe paths")

    actual: set[str] = set()
    for path in RAW_MODEL_ROOT.rglob("*"):
        if path.is_symlink():
            raise GateError(f"raw model tree contains a symlink: {path}")
        if path.is_file():
            rel = path.relative_to(RAW_MODEL_ROOT).as_posix()
            if rel != RAW_EXCLUDED_CACHE_FILE:
                actual.add(rel)
    if actual != set(by_path):
        raise GateError("raw model current file set differs from the frozen 32-file payload inventory")

    observed_rows = []
    stat_rows = []
    for rel in sorted(by_path):
        path = RAW_MODEL_ROOT / rel
        expected = by_path[rel]
        if not path.is_file() or path.stat().st_size != int(expected["size_bytes"]):
            raise GateError(f"raw model size or file presence mismatch: {rel}")
        digest = sha256_file(path)
        if digest != expected["sha256"]:
            raise GateError(f"raw model file SHA256 mismatch: {rel}")
        observed_rows.append({"path": rel, "size_bytes": path.stat().st_size, "sha256": digest})
        st = path.stat()
        stat_rows.append({"path": rel, "size_bytes": st.st_size, "mtime_ns": st.st_mtime_ns, "inode": st.st_ino})

    config = json.loads((RAW_MODEL_ROOT / "config.json").read_text(encoding="utf-8"))
    if sha256_file(RAW_MODEL_ROOT / "config.json") != RAW_CONFIG_SHA256:
        raise GateError("raw Qwen3-8B config SHA256 mismatch")
    if config.get("model_type") != "qwen3" or config.get("architectures") != ["Qwen3ForCausalLM"]:
        raise GateError("raw model config is not the expected native Qwen3ForCausalLM")
    if (RAW_MODEL_ROOT / "adapter_config.json").exists() or any("adapter_model" in row["path"] for row in observed_rows):
        raise GateError("project adapter material found in raw model directory")

    metadata = sorted((RAW_MODEL_ROOT / ".cache/huggingface/download").glob("*.metadata"))
    if not metadata or any(p.read_text(encoding="utf-8").splitlines()[0] != RAW_HF_REVISION for p in metadata):
        raise GateError("Hugging Face cache metadata does not bind all downloaded files to the frozen revision")
    readme = (RAW_MODEL_ROOT / "README.md").read_text(encoding="utf-8", errors="replace")
    if 'model="Qwen/Qwen3-8B"' not in readme and "Qwen/Qwen3-8B" not in readme:
        raise GateError("local model card does not identify Qwen/Qwen3-8B")
    index = json.loads((RAW_MODEL_ROOT / "model.safetensors.index.json").read_text(encoding="utf-8"))
    shards = sorted(set(index.get("weight_map", {}).values()))
    if len(shards) != 5 or any((RAW_MODEL_ROOT / name).is_file() is False for name in shards):
        raise GateError("raw checkpoint does not contain the frozen five-shard safetensors layout")

    return {
        "model_id": RAW_HF_REPO,
        "revision": RAW_HF_REVISION,
        "path": str(RAW_MODEL_ROOT),
        "training_updates_before_eval": 0,
        "project_adapter_loaded": False,
        "source_authorization_sha256": TASK83_AUTH_SHA256,
        "source_claim_sha256": TASK83_CLAIM_SHA256,
        "source_launch_receipt_sha256": TASK83_LAUNCH_SHA256,
        "source_preflight_sha256": TASK83_BASE_PREFLIGHT_SHA256,
        "hash_contract_id": auth["model_hash_contract_id"],
        "payload_sha256": RAW_PAYLOAD_SHA256,
        "config_sha256": RAW_CONFIG_SHA256,
        "file_count": len(observed_rows),
        "payload_bytes": sum(row["size_bytes"] for row in observed_rows),
        "files": observed_rows,
        "file_stat_identity": stat_rows,
        "excluded_cache_metadata_path": RAW_EXCLUDED_CACHE_FILE,
        "config_model_type": config["model_type"],
        "architecture": config["architectures"],
        "safetensors_shards": shards,
    }


def verify_raw_tokenizer(h, split: dict[str, Any], rows: dict[str, dict[str, Any]]) -> dict[str, Any]:
    from transformers import AutoTokenizer
    from formal_v22_stage0a_action_format import ModeAwareTokenizer

    tokenizers = {}
    roots = {
        "RAW_BASE": RAW_MODEL_ROOT,
        "M0": h.EXPECTED_MODELS["M0"]["path"],
        "M2": h.EXPECTED_MODELS["M2"]["path"],
    }
    template_hashes = {}
    file_hashes = {}
    for name, root in roots.items():
        raw = AutoTokenizer.from_pretrained(str(root), local_files_only=True, use_fast=True, trust_remote_code=False)
        raw.padding_side = "left"
        template = getattr(raw, "chat_template", None)
        if not isinstance(template, str):
            raise GateError(f"{name} tokenizer has no resolved chat template")
        template_hashes[name] = hashlib.sha256(template.encode("utf-8")).hexdigest()
        tokenizers[name] = ModeAwareTokenizer(raw, "current_thinking")
        file_hashes[name] = {
            filename: sha256_file(root / filename) if (root / filename).is_file() else None
            for filename in ("tokenizer.json", "tokenizer_config.json", "special_tokens_map.json", "added_tokens.json", "chat_template.jinja")
        }
    if set(template_hashes.values()) != {RAW_TEMPLATE_SHA256}:
        raise GateError("raw/M0/M2 effective chat-template SHA256 differs")

    prompt_lengths = {}
    identity_rows = []
    for task_id in split["heldout_eval_task_ids"]:
        prompt = rows[task_id]["prompt"]
        ids = {
            name: tokenizer.apply_chat_template(prompt, add_generation_prompt=False, tokenize=True)
            for name, tokenizer in tokenizers.items()
        }
        if ids["RAW_BASE"] != ids["M0"] or ids["RAW_BASE"] != ids["M2"]:
            raise GateError(f"raw/M0/M2 prompt token IDs differ for frozen task {task_id}")
        prompt_lengths[task_id] = len(ids["RAW_BASE"])
        identity_rows.append({"task_id": task_id, "token_ids_sha256": hashlib.sha256(json.dumps(ids["RAW_BASE"], separators=(",", ":")).encode()).hexdigest(), "token_count": len(ids["RAW_BASE"])})

    import torch
    if torch.cuda.is_initialized():
        raise GateError("model-free raw tokenizer preflight unexpectedly initialized CUDA")
    return {
        "status": "RAW_M0_M2_TOKEN_IDENTITY_PASS",
        "tokenizer_class": "Qwen2TokenizerFast",
        "vocab_length": len(tokenizers["RAW_BASE"].tokenizer) if hasattr(tokenizers["RAW_BASE"], "tokenizer") else None,
        "effective_chat_template_sha256": template_hashes,
        "tokenizer_file_hashes": file_hashes,
        "all_10_frozen_prompt_token_ids_equal": True,
        "prompt_lengths": prompt_lengths,
        "prompt_token_identity_rows": identity_rows,
        "cuda_initialized": torch.cuda.is_initialized(),
        "model_loads": 0,
        "generation_requests": 0,
    }


def verify_frozen_eval_results(h) -> dict[str, Any]:
    expectations = {
        "M0": (h.RUNS_ROOT / "M0/summary.json", "TASK86_M0_EVAL_COMPLETE", 20),
        "M2": (h.RUNS_ROOT / "M2/summary.json", "TASK86_M2_EVAL_COMPLETE", 9),
        "M3": (TASK86_ROOT / "runs/task86_m3_eval_v2/M3/summary.json", "TASK86_M3_EVAL_COMPLETE", 24),
    }
    observed = {}
    for name, (path, status, count) in expectations.items():
        if not path.is_file():
            raise GateError(f"frozen {name} DEV40 summary is missing")
        row = json.loads(path.read_text(encoding="utf-8"))
        if row.get("status") != status or row.get("completed_trajectories") != 40 or row.get("success_count") != count:
            raise GateError(f"frozen {name} DEV40 result differs from the sealed 40-slot result")
        if row.get("evaluation_manifest_sha256") != TASK86_MANIFEST_SHA256:
            raise GateError(f"frozen {name} evaluation manifest is not the Task86 manifest")
        observed[name] = {"summary_path": str(path), "summary_sha256": sha256_file(path), "status": status, "success_count": count, "completed_trajectories": 40}
    return observed


def verify_cuda_visibility() -> dict[str, Any]:
    value = os.environ.get("CUDA_VISIBLE_DEVICES")
    if value is not None:
        if not value.strip():
            raise GateError("CUDA_VISIBLE_DEVICES is explicitly empty; refuse to create claim")
        parts = [part.strip() for part in value.split(",") if part.strip()]
        if len(parts) != 8:
            raise GateError("CUDA_VISIBLE_DEVICES does not expose all eight authorized devices")
    import torch
    visible_count = torch.cuda.device_count()
    if not torch.cuda.is_available() or visible_count != 8:
        raise GateError(f"evaluation Python process sees {visible_count} CUDA devices, expected eight")
    return {
        "CUDA_VISIBLE_DEVICES": value,
        "torch_cuda_available": True,
        "torch_cuda_device_count": visible_count,
    }


def prepare_context(h):
    if sha256_file(TASK86_MANIFEST) != TASK86_MANIFEST_SHA256:
        raise GateError("Task86 frozen DEV40 manifest SHA256 mismatch")
    if h.sha256_file(h.N20_EVAL_CORE) != TASK86_CORE_SHA256:
        raise GateError("pinned N20 evaluator core SHA256 mismatch")
    common = json.loads((STATUS_ROOT / "CPU_PREFLIGHT.json").read_text(encoding="utf-8"))
    if common.get("status") != "TASK86_M0_M2_CPU_PREFLIGHT_PASS" or common.get("evaluation_manifest_file_sha256") != TASK86_MANIFEST_SHA256:
        raise GateError("copied Task86 model-free preflight does not bind the frozen manifest")

    core, runtime, report, reconstructed_manifest = h._prepare_runtime_and_probe(run_probe=False)
    frozen_manifest = json.loads(TASK86_MANIFEST.read_text(encoding="utf-8"))
    if reconstructed_manifest != frozen_manifest:
        raise GateError("reconstructed Task86 environment/evaluation manifest differs from frozen bytes")
    if report.get("evaluation_manifest_sha256") != TASK86_MANIFEST_SHA256:
        raise GateError("Task86 runtime preparation returned a different manifest identity")
    if sha256_file(TASK86_MANIFEST) != TASK86_MANIFEST_SHA256:
        raise GateError("Task86 manifest changed during preflight")

    split, old_eval, rows, old_entries = h._load_rows_and_manifests()
    task_order = list(split["heldout_eval_task_ids"])
    if len(task_order) != 10 or len(set(task_order)) != 10 or len(frozen_manifest["entries"]) != 40:
        raise GateError("frozen Task86 manifest is not exactly 10 tasks x 4 slots")
    observed_keys = [(e["task_id"], int(e["eval_seed"]), int(e["eval_slot"])) for e in frozen_manifest["entries"]]
    expected_keys = [(task, seed, slot) for task in task_order for seed, slot in ((311, 0), (311, 1), (313, 0), (313, 1))]
    if observed_keys != expected_keys or len(set(observed_keys)) != 40:
        raise GateError("frozen Task86 task/seed/slot order is not exact")

    raw_model = verify_raw_payload()
    raw_tokenizer = verify_raw_tokenizer(h, split, rows)
    prior_results = verify_frozen_eval_results(h)
    return core, runtime, report, frozen_manifest, split, rows, old_entries, raw_model, raw_tokenizer, prior_results


def file_stat_identity_unchanged(identity: dict[str, Any]) -> bool:
    for row in identity.get("file_stat_identity", []):
        path = RAW_MODEL_ROOT / row["path"]
        if not path.is_file():
            return False
        st = path.stat()
        if (st.st_size, st.st_mtime_ns, st.st_ino) != (row["size_bytes"], row["mtime_ns"], row["inode"]):
            return False
    return True


def run_once(h) -> None:
    raise GateError("obsolete duplicate entrypoint is disabled; use main() only")
    if TASK101_ROOT.exists() or TASK101_ROOT.is_symlink():
        raise GateError("Task101 root already exists; no reuse, retry, or resume")
    copy_frozen_cpu_attestations()
    context = prepare_context(h)
    core, runtime, report, manifest, split, rows, old_entries, raw_model, raw_tokenizer, prior_results = context
    if not file_stat_identity_unchanged(raw_model):
        raise GateError("raw model files changed after hash verification")
    resources = h._resource_snapshot()
    cuda_visible = verify_cuda_visibility()
    if resources["disk_free_bytes"] < h.DISK_RESERVATION_BYTES + h.TASK86_EVAL_DISK_GUARD_BYTES:
        raise GateError("fresh disk reserve/guard failed before claim")
    if resources["ram_available_bytes"] < h.RAM_MIN_BYTES:
        raise GateError("fresh host RAM reserve failed before claim")

    raw_model["hf_cache_metadata_revision"] = RAW_HF_REVISION
    raw_model["raw_model_identity_sha256"] = canonical_sha({k: v for k, v in raw_model.items() if k != "file_stat_identity"})
    preflight = {
        "status": "TASK101_RAW_BASE_PREFLIGHT_PASS",
        "scope": "same Task86 10x4 in-pool DEV; not blind/generalization",
        "authorization": AUTHORIZATION,
        "task86_frozen_manifest_path": str(TASK86_MANIFEST),
        "task86_manifest_sha256": TASK86_MANIFEST_SHA256,
        "task86_split_sha256": TASK86_SPLIT_SHA256,
        "task86_parquet_sha256": TASK86_PARQUET_SHA256,
        "task86_harness_path": str(TASK86_HARNESS),
        "task86_harness_sha256": TASK86_HARNESS_SHA256,
        "n20_evaluator_core_sha256": TASK86_CORE_SHA256,
        "task101_runner_path": str(Path(__file__).resolve()),
        "task101_runner_sha256": sha256_file(Path(__file__).resolve()),
        "raw_model": raw_model,
        "raw_tokenizer": raw_tokenizer,
        "frozen_prior_results": prior_results,
        "runtime": runtime,
        "evaluation_settings": manifest["evaluation"],
        "evaluation_settings_sha256": canonical_sha(manifest["evaluation"]),
        "trajectory_count": 40,
        "max_generation_requests": 320,
        "max_optimizer_updates": 0,
        "endpoint_evaluations": 0,
        "model_loads_before_claim": 0,
        "model_calls_before_claim": 0,
        "cuda_visible_devices": cuda_visible,
        "resource_snapshot_sha256": canonical_sha(resources),
        "free_bytes": resources["disk_free_bytes"],
        "resources": resources,
        "created_unix": time.time(),
    }
    write_exclusive_json(PREFLIGHT_PATH, preflight)
    write_exclusive_json(RESOURCE_PATH, resources)
    write_exclusive_json(MODEL_IDENTITY_PATH, raw_model)
    print(json.dumps({"stage": "PRECLAIM_GATES_PASS", "model": RAW_HF_REPO, "revision": RAW_HF_REVISION,
                      "manifest_sha256": TASK86_MANIFEST_SHA256, "resource_snapshot_sha256": canonical_sha(resources),
                      "free_bytes": resources["disk_free_bytes"], "ram_available_bytes": resources["ram_available_bytes"],
                      "cuda_visible_devices": cuda_visible}, sort_keys=True), flush=True)

    # Recheck mutable gates immediately before the one-shot boundary.
    fresh_resources = h._resource_snapshot()
    if not file_stat_identity_unchanged(raw_model):
        raise GateError("raw model stat identity changed immediately before claim")
    if fresh_resources["disk_free_bytes"] < h.DISK_RESERVATION_BYTES + h.TASK86_EVAL_DISK_GUARD_BYTES:
        raise GateError("fresh disk reserve/guard failed immediately before claim")
    if fresh_resources["ram_available_bytes"] < h.RAM_MIN_BYTES:
        raise GateError("fresh host RAM reserve failed immediately before claim")
    if TASK86_MANIFEST.is_symlink() or sha256_file(TASK86_MANIFEST) != TASK86_MANIFEST_SHA256:
        raise GateError("frozen manifest changed immediately before claim")
    if CLAIM_PATH.exists() or CLAIM_PATH.is_symlink() or RUN_ROOT.exists() or RUN_ROOT.is_symlink():
        raise GateError("Task101 claim or run root already exists; no retry/resume")

    entries = manifest["entries"]
    heldout_rows = {task: rows[task] for task in split["heldout_eval_task_ids"]}
    # Fully configure the pinned core before consuming the one-shot claim.
    core.MODEL = RAW_MODEL_ROOT
    core.RUN_DIR = RUN_ROOT
    core.PREFLIGHT_PATH = PREFLIGHT_PATH
    core.CONDITION = RAW_CONDITION
    core.SUMMARY_STATUS = RAW_SUMMARY_STATUS
    core.EVALUATION_SCOPE = manifest["scope"]
    core.PARENT_TRAINING_UPDATES = 0
    core.CHECKPOINT_TREE_SHA256 = RAW_PAYLOAD_SHA256
    core.PARENT_TRAINING_EVIDENCE = {
        "model_lineage": "original Qwen/Qwen3-8B at frozen official revision; no project SFT/merged-SFT/GRPO/Hindsight weights",
        "raw_model_payload_sha256": RAW_PAYLOAD_SHA256,
        "source_task83_raw_model_auth_sha256": TASK83_AUTH_SHA256,
        "evaluation_optimizer_updates": 0,
    }
    core.EXPECTED_MANIFEST_SHA256 = TASK86_MANIFEST_SHA256
    core.EXPECTED_PARQUET_SHA256 = TASK86_PARQUET_SHA256
    core.EXPECTED_MODEL_CONFIG_SHA256 = RAW_CONFIG_SHA256
    core.DISK_GUARD_BYTES = h.TASK86_EVAL_DISK_GUARD_BYTES
    core.VLLM_HF_OVERRIDES = {}
    core.EVALUATION_RUNTIME_EVIDENCE = {
        "task101_runner_sha256": preflight["task101_runner_sha256"],
        "task86_harness_sha256": TASK86_HARNESS_SHA256,
        "task86_manifest_sha256": TASK86_MANIFEST_SHA256,
        "pinned_n20_evaluator_core_sha256": TASK86_CORE_SHA256,
        "raw_model_identity_sha256": raw_model["raw_model_identity_sha256"],
        "raw_payload_sha256": RAW_PAYLOAD_SHA256,
        "runtime": runtime,
        "resource_snapshot_sha256": canonical_sha(fresh_resources),
    }
    core.MAX_INPUT_TOKENS = h.MAX_INPUT_TOKENS
    core.MAX_GENERATE_TOKENS_PER_TURN = h.MAX_GENERATE_TOKENS_PER_TURN
    core.MAX_TURNS = h.MAX_TURNS
    core.MAX_OUTPUT_CHARS = h.MAX_OUTPUT_CHARS
    core.MODEL_CALL_CEILING = h.MODEL_CALL_CEILING_PER_CONDITION

    claim = {
        "status": "TASK101_RAW_BASE_EVAL_CLAIM_CONSUMED",
        "condition": RAW_CONDITION,
        "authorization": AUTHORIZATION,
        "model_id": RAW_HF_REPO,
        "model_revision": RAW_HF_REVISION,
        "model_payload_sha256": RAW_PAYLOAD_SHA256,
        "evaluation_manifest_sha256": TASK86_MANIFEST_SHA256,
        "task101_preflight_sha256": sha256_file(PREFLIGHT_PATH),
        "task101_runner_sha256": preflight["task101_runner_sha256"],
        "task86_harness_sha256": TASK86_HARNESS_SHA256,
        "evaluator_core_sha256": TASK86_CORE_SHA256,
        "resource_snapshot": fresh_resources,
        "max_trajectories": 40,
        "max_generation_requests": 320,
        "max_turns_per_trajectory": 8,
        "optimizer_updates": 0,
        "no_retry_or_resume": True,
        "consumed_unix": time.time(),
    }
    claim_sha = write_exclusive_json(CLAIM_PATH, claim)
    core.EVALUATION_RUNTIME_EVIDENCE["claim_sha256"] = claim_sha
    print(json.dumps({"stage": "CLAIM_CONSUMED_LAUNCHING", "claim_sha256": claim_sha,
                      "run_root": str(RUN_ROOT), "model": RAW_HF_REPO}, sort_keys=True), flush=True)

    # The next operation is the frozen inference loop. Any failure consumes the slot.
    core.run_base(manifest, entries, heldout_rows,
                  {**preflight, "free_bytes": fresh_resources["disk_free_bytes"], "evaluator_script_sha256": TASK86_CORE_SHA256})

    summary = json.loads((RUN_ROOT / "summary.json").read_text(encoding="utf-8"))
    if summary.get("status") != RAW_SUMMARY_STATUS or summary.get("completed_trajectories") != 40:
        raise GateError("Task101 evaluation ended without a complete 40-trajectory summary; no retry")
    if int(summary.get("model_calls", -1)) > 320 or summary.get("optimizer_updates") != 0:
        raise GateError("Task101 evaluation exceeded the frozen one-pass budget")


def main() -> None:
    if TASK101_ROOT.exists() or TASK101_ROOT.is_symlink():
        raise GateError("Task101 root already exists; no claim reuse or retry")
    h = load_frozen_harness()
    h.STATUS_ROOT = STATUS_ROOT
    copy_frozen_cpu_attestations()
    # prepare_context runs entirely model-free; it performs the actual Task86
    # source/SIF/tokenizer/protocol checks and additionally binds raw weights.
    context = prepare_context(h)
    core, runtime, report, manifest, split, rows, old_entries, raw_model, raw_tokenizer, prior_results = context
    if not file_stat_identity_unchanged(raw_model):
        raise GateError("raw model files changed after preflight verification")
    resources = h._resource_snapshot()
    cuda_visible = verify_cuda_visibility()
    if resources["disk_free_bytes"] < h.DISK_RESERVATION_BYTES + h.TASK86_EVAL_DISK_GUARD_BYTES:
        raise GateError("fresh disk reserve/guard failed before claim")
    if resources["ram_available_bytes"] < h.RAM_MIN_BYTES:
        raise GateError("fresh host RAM reserve failed before claim")
    preflight = {
        "status": "TASK101_RAW_BASE_PREFLIGHT_PASS",
        "scope": "same Task86 10x4 in-pool DEV; not blind/generalization",
        "authorization": AUTHORIZATION,
        "task86_frozen_manifest_path": str(TASK86_MANIFEST),
        "task86_manifest_sha256": TASK86_MANIFEST_SHA256,
        "task86_split_sha256": TASK86_SPLIT_SHA256,
        "task86_parquet_sha256": TASK86_PARQUET_SHA256,
        "task86_harness_path": str(TASK86_HARNESS),
        "task86_harness_sha256": TASK86_HARNESS_SHA256,
        "n20_evaluator_core_sha256": TASK86_CORE_SHA256,
        "task101_runner_path": str(Path(__file__).resolve()),
        "task101_runner_sha256": sha256_file(Path(__file__).resolve()),
        "raw_model": raw_model,
        "raw_tokenizer": raw_tokenizer,
        "frozen_prior_results": prior_results,
        "runtime": runtime,
        "evaluation_settings": manifest["evaluation"],
        "evaluation_settings_sha256": canonical_sha(manifest["evaluation"]),
        "trajectory_count": 40,
        "max_generation_requests": 320,
        "max_optimizer_updates": 0,
        "endpoint_evaluations": 0,
        "model_loads_before_claim": 0,
        "model_calls_before_claim": 0,
        "cuda_visible_devices": cuda_visible,
        "resource_snapshot_sha256": canonical_sha(resources),
        "free_bytes": resources["disk_free_bytes"],
        "resources": resources,
        "created_unix": time.time(),
    }
    write_exclusive_json(PREFLIGHT_PATH, preflight)
    write_exclusive_json(RESOURCE_PATH, resources)
    write_exclusive_json(MODEL_IDENTITY_PATH, raw_model)
    print(json.dumps({"stage": "PRECLAIM_GATES_PASS", "model": RAW_HF_REPO, "revision": RAW_HF_REVISION,
                      "manifest_sha256": TASK86_MANIFEST_SHA256, "resource_snapshot_sha256": canonical_sha(resources),
                      "free_bytes": resources["disk_free_bytes"], "ram_available_bytes": resources["ram_available_bytes"],
                      "cuda_visible_devices": cuda_visible}, sort_keys=True), flush=True)

    # Recheck mutable gates immediately before the one-shot boundary.
    fresh_resources = h._resource_snapshot()
    if not file_stat_identity_unchanged(raw_model):
        raise GateError("raw model stat identity changed immediately before claim")
    if fresh_resources["disk_free_bytes"] < h.DISK_RESERVATION_BYTES + h.TASK86_EVAL_DISK_GUARD_BYTES:
        raise GateError("fresh disk reserve/guard failed immediately before claim")
    if fresh_resources["ram_available_bytes"] < h.RAM_MIN_BYTES:
        raise GateError("fresh host RAM reserve failed immediately before claim")
    if TASK86_MANIFEST.is_symlink() or sha256_file(TASK86_MANIFEST) != TASK86_MANIFEST_SHA256:
        raise GateError("frozen manifest changed immediately before claim")
    if CLAIM_PATH.exists() or CLAIM_PATH.is_symlink() or RUN_ROOT.exists() or RUN_ROOT.is_symlink():
        raise GateError("Task101 claim or run root already exists; no retry/resume")

    entries = manifest["entries"]
    heldout_rows = {task: rows[task] for task in split["heldout_eval_task_ids"]}
    # Fully configure the pinned core before consuming the one-shot claim.
    core.MODEL = RAW_MODEL_ROOT
    core.RUN_DIR = RUN_ROOT
    core.PREFLIGHT_PATH = PREFLIGHT_PATH
    core.CONDITION = RAW_CONDITION
    core.SUMMARY_STATUS = RAW_SUMMARY_STATUS
    core.EVALUATION_SCOPE = manifest["scope"]
    core.PARENT_TRAINING_UPDATES = 0
    core.CHECKPOINT_TREE_SHA256 = RAW_PAYLOAD_SHA256
    core.PARENT_TRAINING_EVIDENCE = {
        "model_lineage": "original Qwen/Qwen3-8B at frozen official revision; no project SFT/merged-SFT/GRPO/Hindsight weights",
        "raw_model_payload_sha256": RAW_PAYLOAD_SHA256,
        "source_task83_raw_model_auth_sha256": TASK83_AUTH_SHA256,
        "evaluation_optimizer_updates": 0,
    }
    core.EXPECTED_MANIFEST_SHA256 = TASK86_MANIFEST_SHA256
    core.EXPECTED_PARQUET_SHA256 = TASK86_PARQUET_SHA256
    core.EXPECTED_MODEL_CONFIG_SHA256 = RAW_CONFIG_SHA256
    core.DISK_GUARD_BYTES = h.TASK86_EVAL_DISK_GUARD_BYTES
    core.VLLM_HF_OVERRIDES = {}
    core.EVALUATION_RUNTIME_EVIDENCE = {
        "task101_runner_sha256": preflight["task101_runner_sha256"],
        "task86_harness_sha256": TASK86_HARNESS_SHA256,
        "task86_manifest_sha256": TASK86_MANIFEST_SHA256,
        "pinned_n20_evaluator_core_sha256": TASK86_CORE_SHA256,
        "raw_model_identity_sha256": raw_model["raw_model_identity_sha256"],
        "raw_payload_sha256": RAW_PAYLOAD_SHA256,
        "runtime": runtime,
        "resource_snapshot_sha256": canonical_sha(fresh_resources),
    }
    core.MAX_INPUT_TOKENS = h.MAX_INPUT_TOKENS
    core.MAX_GENERATE_TOKENS_PER_TURN = h.MAX_GENERATE_TOKENS_PER_TURN
    core.MAX_TURNS = h.MAX_TURNS
    core.MAX_OUTPUT_CHARS = h.MAX_OUTPUT_CHARS
    core.MODEL_CALL_CEILING = h.MODEL_CALL_CEILING_PER_CONDITION

    claim = {
        "status": "TASK101_RAW_BASE_EVAL_CLAIM_CONSUMED",
        "condition": RAW_CONDITION,
        "authorization": AUTHORIZATION,
        "model_id": RAW_HF_REPO,
        "model_revision": RAW_HF_REVISION,
        "model_payload_sha256": RAW_PAYLOAD_SHA256,
        "evaluation_manifest_sha256": TASK86_MANIFEST_SHA256,
        "task101_preflight_sha256": sha256_file(PREFLIGHT_PATH),
        "task101_runner_sha256": preflight["task101_runner_sha256"],
        "task86_harness_sha256": TASK86_HARNESS_SHA256,
        "evaluator_core_sha256": TASK86_CORE_SHA256,
        "resource_snapshot": fresh_resources,
        "max_trajectories": 40,
        "max_generation_requests": 320,
        "max_turns_per_trajectory": 8,
        "optimizer_updates": 0,
        "no_retry_or_resume": True,
        "consumed_unix": time.time(),
    }
    claim_sha = write_exclusive_json(CLAIM_PATH, claim)
    core.EVALUATION_RUNTIME_EVIDENCE["claim_sha256"] = claim_sha
    print(json.dumps({"stage": "CLAIM_CONSUMED_LAUNCHING", "claim_sha256": claim_sha,
                      "run_root": str(RUN_ROOT), "model": RAW_HF_REPO}, sort_keys=True), flush=True)

    # The next operation is the frozen inference loop. Any failure consumes the slot.
    core.run_base(manifest, entries, heldout_rows,
                  {**preflight, "free_bytes": fresh_resources["disk_free_bytes"], "evaluator_script_sha256": TASK86_CORE_SHA256})

    summary = json.loads((RUN_ROOT / "summary.json").read_text(encoding="utf-8"))
    if summary.get("status") != RAW_SUMMARY_STATUS or summary.get("completed_trajectories") != 40:
        raise GateError("Task101 evaluation ended without a complete 40-trajectory summary; no retry")
    if int(summary.get("model_calls", -1)) > 320 or summary.get("optimizer_updates") != 0:
        raise GateError("Task101 evaluation exceeded the frozen one-pass budget")


if __name__ == "__main__":
    try:
        main()
    except Exception as exc:
        print(json.dumps({"status": "TASK101_RAW_BASE_FAIL_CLOSED", "error_type": type(exc).__name__, "error": str(exc)}, sort_keys=True), file=sys.stderr, flush=True)
        raise
