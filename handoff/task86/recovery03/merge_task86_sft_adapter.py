#!/usr/bin/env python3
"""CPU-only, one-shot merge of the sealed Recovery-03 SFT adapter into M2."""
from __future__ import annotations

import argparse
import hashlib
import json
import os
from pathlib import Path
import shutil
import tempfile
import time


TASK_ROOT = Path("/mnt/data/ywj/task86_sft_grpo_20261018")
BASE_ROOT = Path("/mnt/data/ywj/task83_sft_cpu_audit_20261017/cpu_impl/status/sft_candidate1_qwen3_8b_merged_seed17")
BASE_RECEIPT = TASK_ROOT.parent / "task83_sft_cpu_audit_20261017/cpu_impl/status/TASK83_MERGE_RECOVERY_RECEIPT_V2.json"
RUN_ROOT = TASK_ROOT / "runs/sft_terminal_action_lora_seed17_recovery03"
ADAPTER_ROOT = RUN_ROOT / "adapter"
SFT_RECEIPT = RUN_ROOT / "TASK86_SFT_RECEIPT.json"
CONFIG_PATH = TASK_ROOT / "manifests/TASK86_SFT_CONFIG.json"
OUTPUT_ROOT = TASK_ROOT / "models/m2_terminal_sft_recovery03"
STAGING_ROOT = TASK_ROOT / "models/.m2_terminal_sft_recovery03.staging"
MERGE_CLAIM = TASK_ROOT / "status/TASK86_M2_RECOVERY03_MERGE_CLAIM.json"
MERGE_RECEIPT = TASK_ROOT / "status/TASK86_M2_RECOVERY03_MERGE_RECEIPT.json"
EXPECTED_BASE_TREE_SHA256 = "54d03d8193142a59c7ca05cc15cf504d64bd64d52583ebb340871bb4675e43db"
EXPECTED_BASE_RECEIPT_SHA256 = "14760d3e9f004b15f13bd44b1b153ea2652d0df796ba5b288cd9c22a7d601402"
EXPECTED_ADAPTER_SHA256 = "86c321bd9efea2cb42517117ad3c3b5c4e0a686504e800c15c9112a013cd611f"
EXPECTED_SFT_RECEIPT_SHA256 = "7769a88fcce5322be6014b6e2dfa5508f9ad11c461d751a6752fa8435fc96aa9"
EXPECTED_CONFIG_SHA256 = "e61655bab27d965cccdcf5d598c74008279948c711a782b5db72d5b748bc194b"
EXPECTED_SOURCE_COMMIT = "6e8516db54fcd9ba802250a92e28d12a9374e06b"
MIN_FREE_BYTES = 300_000_000_000
RESERVATION_BYTES = 250_000_000_000


def sha256(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as stream:
        for block in iter(lambda: stream.read(1024 * 1024), b""):
            h.update(block)
    return h.hexdigest()


def inventory(root: Path) -> tuple[str, list[dict[str, object]]]:
    records: list[dict[str, object]] = []
    for path in sorted(root.rglob("*")):
        if path.is_symlink():
            raise RuntimeError(f"unexpected symlink in model tree: {path}")
        if path.is_file():
            records.append({"path": path.relative_to(root).as_posix(),
                            "size_bytes": path.stat().st_size,
                            "sha256": sha256(path)})
    canonical = "\n".join(f"{row['path']}\t{row['size_bytes']}\t{row['sha256']}"
                          for row in records) + "\n"
    return hashlib.sha256(canonical.encode()).hexdigest(), records


def write_exclusive(path: Path, value: dict[str, object]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    data = (json.dumps(value, sort_keys=True, indent=2) + "\n").encode()
    fd, temporary = tempfile.mkstemp(prefix=f".{path.name}.", dir=path.parent)
    try:
        with os.fdopen(fd, "wb") as f:
            f.write(data)
            f.flush()
            os.fsync(f.fileno())
        os.link(temporary, path)
        dfd = os.open(path.parent, os.O_RDONLY)
        try:
            os.fsync(dfd)
        finally:
            os.close(dfd)
    finally:
        try:
            os.unlink(temporary)
        except FileNotFoundError:
            pass


def main() -> int:
    parser = argparse.ArgumentParser()
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("--preflight-only", action="store_true")
    mode.add_argument("--execute", action="store_true")
    args = parser.parse_args()
    import torch

    if os.environ.get("CUDA_VISIBLE_DEVICES") != "":
        raise RuntimeError("M2 merge must be CPU-only; CUDA_VISIBLE_DEVICES must be empty")
    if torch.cuda.is_initialized():
        raise RuntimeError("CUDA was initialized; refusing CPU-only M2 merge")
    for p in (BASE_ROOT, BASE_RECEIPT, ADAPTER_ROOT, SFT_RECEIPT, CONFIG_PATH):
        if not p.exists() or p.is_symlink():
            raise FileNotFoundError(f"required M2 merge input missing or symlinked: {p}")
    if any(p.exists() for p in (OUTPUT_ROOT, STAGING_ROOT, MERGE_CLAIM, MERGE_RECEIPT)):
        raise FileExistsError("Recovery-03 M2 merge output/claim already exists; no overwrite")
    if sha256(BASE_RECEIPT) != EXPECTED_BASE_RECEIPT_SHA256:
        raise RuntimeError("frozen Task83 M0 receipt hash mismatch")
    if sha256(CONFIG_PATH) != EXPECTED_CONFIG_SHA256:
        raise RuntimeError("frozen Task86 SFT config hash mismatch")
    base_receipt = json.loads(BASE_RECEIPT.read_text())
    expected_files = {r["path"]: (int(r["size_bytes"]), r["sha256"])
                      for r in base_receipt["final_files"]}
    if len(expected_files) != 14 or base_receipt.get("final_tree_inventory_sha256") != EXPECTED_BASE_TREE_SHA256:
        raise RuntimeError("frozen M0 inventory receipt is invalid")
    actual_tree_hash, actual_files = inventory(BASE_ROOT)
    if {r["path"]: (r["size_bytes"], r["sha256"]) for r in actual_files} != expected_files:
        raise RuntimeError("actual M0 files differ from signed receipt")
    if sha256(ADAPTER_ROOT / "adapter_model.safetensors") != EXPECTED_ADAPTER_SHA256:
        raise RuntimeError("Recovery-03 adapter hash mismatch")
    if sha256(SFT_RECEIPT) != EXPECTED_SFT_RECEIPT_SHA256:
        raise RuntimeError("Recovery-03 SFT receipt hash mismatch")
    sft = json.loads(SFT_RECEIPT.read_text())
    if (sft.get("status") != "TASK86_SFT_ADAPTER_COMPLETE"
            or sft.get("global_step") != 17 or sft.get("optimizer_updates") != 17
            or sft.get("real_sft_action_examples") != 135
            or sft.get("adapter_sha256") != EXPECTED_ADAPTER_SHA256):
        raise RuntimeError("SFT completion receipt does not certify the frozen 17-update result")
    adapter_config = json.loads((ADAPTER_ROOT / "adapter_config.json").read_text())
    if (adapter_config.get("base_model_name_or_path") != str(BASE_ROOT)
            or adapter_config.get("peft_type") != "LORA"
            or adapter_config.get("r") != 8 or adapter_config.get("lora_alpha") != 16
            or set(adapter_config.get("target_modules", [])) !=
            {"q_proj", "k_proj", "v_proj", "o_proj"}):
        raise RuntimeError("saved adapter config differs from frozen Task86 LoRA binding")
    stat = shutil.disk_usage(TASK_ROOT)
    available_ram = int(next(line.split()[1] for line in Path("/proc/meminfo").read_text().splitlines()
                             if line.startswith("MemAvailable:"))) * 1024
    if stat.free - RESERVATION_BYTES < MIN_FREE_BYTES or available_ram < 64_000_000_000:
        raise RuntimeError(f"M2 merge resource gate failed: free={stat.free}, RAM={available_ram}")

    preflight = {
        "status": "TASK86_M2_RECOVERY03_CPU_MERGE_PREFLIGHT_PASS",
        "merge_script_sha256": sha256(Path(__file__).resolve()),
        "source_commit": EXPECTED_SOURCE_COMMIT,
        "base_tree_sha256": EXPECTED_BASE_TREE_SHA256,
        "base_receipt_sha256": EXPECTED_BASE_RECEIPT_SHA256,
        "base_model_file_audit_sha256": actual_tree_hash,
        "adapter_sha256": EXPECTED_ADAPTER_SHA256,
        "sft_receipt_sha256": EXPECTED_SFT_RECEIPT_SHA256,
        "config_sha256": EXPECTED_CONFIG_SHA256,
        "free_disk_bytes": stat.free,
        "disk_reservation_bytes": RESERVATION_BYTES,
        "projected_free_disk_bytes": stat.free - RESERVATION_BYTES,
        "available_ram_bytes": available_ram,
        "cuda_visible_devices": "", "cuda_initialized": False,
        "model_loads": 0, "adapter_loads": 0, "forward_calls": 0,
        "generation": 0, "optimizer_updates": 0, "endpoint_evaluations": 0,
        "output_root_absent": True, "staging_root_absent": True,
        "merge_claim_absent": True, "merge_receipt_absent": True,
    }
    if args.preflight_only:
        print(json.dumps(preflight, sort_keys=True))
        return 0

    write_exclusive(MERGE_CLAIM, {
        "schema": "TASK86_M2_RECOVERY03_CPU_MERGE_CLAIM_V1",
        "merge_script_sha256": sha256(Path(__file__).resolve()),
        "source_commit": EXPECTED_SOURCE_COMMIT,
        "base_tree_sha256": EXPECTED_BASE_TREE_SHA256,
        "base_receipt_sha256": EXPECTED_BASE_RECEIPT_SHA256,
        "base_model_file_audit_sha256": actual_tree_hash,
        "adapter_sha256": EXPECTED_ADAPTER_SHA256,
        "sft_receipt_sha256": EXPECTED_SFT_RECEIPT_SHA256,
        "config_sha256": EXPECTED_CONFIG_SHA256,
        "output_root": str(OUTPUT_ROOT), "staging_root": str(STAGING_ROOT),
        "cuda_visible_devices": "", "cuda_initialized": False,
        "generation": 0, "optimizer_updates": 0, "endpoint_evaluations": 0,
        "status": "CLAIM_CONSUMED", "created_at_epoch": time.time()})

    STAGING_ROOT.parent.mkdir(parents=True, exist_ok=True)
    STAGING_ROOT.mkdir(mode=0o700)
    from peft import PeftModel
    from transformers import AutoModelForCausalLM, AutoTokenizer, AutoConfig

    model = AutoModelForCausalLM.from_pretrained(
        str(BASE_ROOT), local_files_only=True, trust_remote_code=False,
        torch_dtype=torch.bfloat16, low_cpu_mem_usage=True, device_map={"": "cpu"})
    model = PeftModel.from_pretrained(model, str(ADAPTER_ROOT),
                                      is_trainable=False, local_files_only=True)
    merged = model.merge_and_unload(safe_merge=True)
    if torch.cuda.is_initialized():
        raise RuntimeError("CUDA initialized during CPU merge")
    merged.save_pretrained(str(STAGING_ROOT), safe_serialization=True,
                           max_shard_size="5GB")
    tokenizer = AutoTokenizer.from_pretrained(
        str(ADAPTER_ROOT), local_files_only=True, trust_remote_code=False, use_fast=True)
    tokenizer.save_pretrained(STAGING_ROOT)
    AutoConfig.from_pretrained(STAGING_ROOT, local_files_only=True,
                               trust_remote_code=False)
    tree_hash, files = inventory(STAGING_ROOT)
    if not files or not any(str(row["path"]).endswith(".safetensors") for row in files):
        raise RuntimeError("merged M2 output lacks safetensors weights")
    if tree_hash == actual_tree_hash:
        raise RuntimeError("merged M2 tree is byte-identical to M0 despite the trained adapter")
    if torch.cuda.is_initialized():
        raise RuntimeError("CUDA initialized after M2 save")

    os.rename(STAGING_ROOT, OUTPUT_ROOT)
    dfd = os.open(OUTPUT_ROOT.parent, os.O_RDONLY)
    try:
        os.fsync(dfd)
    finally:
        os.close(dfd)
    receipt = {
        "status": "TASK86_M2_RECOVERY03_MERGE_COMPLETE",
        "merge_script_sha256": sha256(Path(__file__).resolve()),
        "source_commit": EXPECTED_SOURCE_COMMIT,
        "base_model_tree_sha256": EXPECTED_BASE_TREE_SHA256,
        "base_model_file_audit_sha256": actual_tree_hash,
        "adapter_sha256": EXPECTED_ADAPTER_SHA256,
        "sft_receipt_sha256": EXPECTED_SFT_RECEIPT_SHA256,
        "config_sha256": EXPECTED_CONFIG_SHA256,
        "merged_model_root": str(OUTPUT_ROOT),
        "merged_tree_inventory_sha256": tree_hash,
        "m2_tree_differs_from_m0_bytes": True,
        "merged_files": files,
        "model_loads": 1, "adapter_loads": 1, "merge_operations": 1,
        "forward_calls": 0, "generation": 0, "optimizer_updates": 0,
        "endpoint_evaluations": 0, "cuda_initialized": False,
    }
    write_exclusive(MERGE_RECEIPT, receipt)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
