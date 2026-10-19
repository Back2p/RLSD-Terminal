#!/usr/bin/env python3
"""Task98 CPU-only SFT-adapter merge into a distinct M2' model tree."""
from __future__ import annotations

import argparse
import gc
import hashlib
import json
import math
import os
from pathlib import Path
import shutil
import sys
import time
from typing import Any

HERE = Path(__file__).resolve().parent
RUNTIME = HERE.parents[1] / "task98r" / "runtime"
if str(RUNTIME) not in sys.path:
    sys.path.insert(0, str(RUNTIME))

from task98_identity import M0_CONFIG_SHA256, M0_RECEIPT_SHA256, M0_TREE_SHA256, sha256_file, verify_m0_tree
from task98_provenance import (
    TREE_HASH_ALGORITHM, canonical_bytes, canonical_sha, validate_sft_receipt,
    artifact_tree_identity,
)

SCIENCE_CONFIG = HERE.parent / "config" / "task98_prod_science.json"
M0_ROOT = Path("/mnt/data/ywj/task83_sft_cpu_audit_20261017/cpu_impl/status/sft_candidate1_qwen3_8b_merged_seed17")
M0_RECEIPT = Path("/mnt/data/ywj/task83_sft_cpu_audit_20261017/cpu_impl/status/TASK83_MERGE_RECOVERY_RECEIPT_V2.json")
M0_CONFIG = M0_ROOT / "config.json"


def expected_m2prime_root(run_root: Path) -> Path:
    """Resolve the immutable per-attempt M2' location from the frozen layout."""
    root = Path(run_root)
    if not root.is_absolute() or root.name not in {f"attempt-{index:02d}" for index in range(1, 4)}:
        raise ValueError("Task98 merge requires an absolute, authorized attempt-01..03 root")
    config = json.loads(SCIENCE_CONFIG.read_text(encoding="utf-8"))
    attempts_root = Path(config["path_policy"]["attempts_root"])
    if root.resolve(strict=False) != (attempts_root / root.name).resolve(strict=False):
        raise ValueError("Task98 merge attempt root differs from the frozen attempts namespace")
    if config["path_policy"]["attempt_layout"]["m2_prime"] != "attempt-NN/models/m2_prime":
        raise ValueError("Task98 frozen M2' relative path policy changed")
    expected = root / "models" / "m2_prime"
    if not expected.resolve(strict=False).is_relative_to(root.resolve(strict=False)):
        raise ValueError("Task98 M2' output escaped its attempt root")
    return expected


def _write_exclusive(path: Path, value: dict[str, Any]) -> str:
    path.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
    raw = (json.dumps(value, sort_keys=True, indent=2, ensure_ascii=False) + "\n").encode()
    fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
    try:
        with os.fdopen(fd, "wb", closefd=False) as stream:
            stream.write(raw)
            stream.flush()
            os.fsync(fd)
    finally:
        os.close(fd)
    dfd = os.open(path.parent, os.O_RDONLY)
    try:
        os.fsync(dfd)
    finally:
        os.close(dfd)
    return hashlib.sha256(raw).hexdigest()


def _tensor_digest(tensor: Any, torch: Any) -> str:
    value = tensor.detach().to(device="cpu").contiguous()
    if value.dtype == torch.bfloat16:
        payload = value.view(torch.uint16).numpy().tobytes()
    else:
        payload = value.numpy().tobytes()
    return hashlib.sha256(str(value.dtype).encode() + b"\0" + payload).hexdigest()


def parameter_change_summary(before: dict[str, str], after: dict[str, str],
                             parameter_shapes: dict[str, tuple[int, ...]]) -> dict[str, Any]:
    """Compare exact named parameter byte digests without retaining a second model."""
    if set(before) != set(after) or set(before) != set(parameter_shapes):
        raise ValueError("Task98 merge changed the M0 parameter-name/shape inventory")
    changed = sorted(name for name in before if before[name] != after[name])
    return {
        "parameter_count": len(before),
        "changed_parameter_count": len(changed),
        "changed_parameter_names_sha256": hashlib.sha256(
            "\n".join(changed).encode("utf-8")
        ).hexdigest(),
        "changed_parameter_elements": sum(
            math.prod(parameter_shapes[name]) for name in changed
        ),
    }


def verify_seven_shard_index(model_root: Path) -> dict[str, Any]:
    """Require a complete, exact seven-file HF safetensors shard index."""
    index_path = model_root / "model.safetensors.index.json"
    if index_path.is_symlink() or not index_path.is_file():
        raise ValueError("Task98 M2' requires model.safetensors.index.json")
    index = json.loads(index_path.read_text(encoding="utf-8"))
    weight_map = index.get("weight_map")
    if not isinstance(weight_map, dict) or not weight_map:
        raise ValueError("Task98 M2' safetensors index has no weight_map")
    shard_names = sorted(set(weight_map.values()))
    expected_names = [f"model-{i:05d}-of-00007.safetensors" for i in range(1, 8)]
    if shard_names != expected_names:
        raise ValueError(f"Task98 M2' must contain exactly seven indexed shards: {shard_names}")
    actual_names = sorted(path.name for path in model_root.glob("model-*.safetensors"))
    if actual_names != expected_names:
        raise ValueError("Task98 M2' has missing or unindexed safetensors shards")
    for shard_name in expected_names:
        shard = model_root / shard_name
        if shard.is_symlink() or not shard.is_file() or shard.stat().st_size <= 0:
            raise ValueError(f"Task98 M2' shard is missing, empty, or indirect: {shard_name}")
    return {"index_path": str(index_path), "weight_key_count": len(weight_map),
            "shard_count": len(expected_names), "shards": [
                {"path": name, "size_bytes": (model_root / name).stat().st_size}
                for name in expected_names
            ]}


def validate_merge_inputs(*, sft_receipt_path: Path, m2prime_root: Path,
                          run_root: Path, require_claim: bool = True) -> dict[str, Any]:
    if require_claim:
        claim_path = run_root / "TASK98_PROD_TRAIN_CLAIM.json"
        if os.environ.get("TASK98_PROD_TRAIN_CLAIM_SHA256") != sha256_file(claim_path):
            raise PermissionError("Task98 merge is not bound to the consumed chain claim")
    if os.environ.get("CUDA_VISIBLE_DEVICES") != "":
        raise RuntimeError("Task98 M2' merge requires CUDA_VISIBLE_DEVICES empty")
    config = json.loads(SCIENCE_CONFIG.read_text(encoding="utf-8"))
    config_sha = sha256_file(RUNTIME / "../config/task98_sft_config.json")
    # Each independent train claim owns a fresh attempt root. The frozen
    # contract binds the relative layout; it must not collapse attempts onto
    # one reusable, fixed M2' directory.
    expected_path = expected_m2prime_root(run_root)
    if m2prime_root.resolve(strict=False) != expected_path.resolve(strict=False):
        raise ValueError("Task98 merge output differs from the frozen M2' path")
    if m2prime_root.exists() or m2prime_root.is_symlink():
        raise FileExistsError("Task98 M2' output already exists; no overwrite/retry")
    if (run_root / "merge_staging").exists():
        raise FileExistsError("Task98 merge staging exists; no resume/retry")
    model = verify_m0_tree(M0_ROOT, M0_RECEIPT, M0_CONFIG)
    sft_receipt = json.loads(sft_receipt_path.read_text(encoding="utf-8"))
    validate_sft_receipt(sft_receipt, task98_sft_config_sha256=config_sha)
    adapter_root = Path(sft_receipt["adapter_root"])
    adapter_identity = artifact_tree_identity(adapter_root)
    if adapter_identity["tree_sha256"] != sft_receipt["adapter_tree_sha256"]:
        raise ValueError("Task98 SFT adapter no longer matches its completion receipt")
    return {"m0": model, "m0_task98_tree": artifact_tree_identity(M0_ROOT),
            "sft_receipt_sha256": canonical_sha(sft_receipt),
            "adapter_tree_sha256": adapter_identity["tree_sha256"],
            "adapter_root": str(adapter_root.resolve()),
            "sft_config_sha256": config_sha, "m2prime_root": str(expected_path)}


def execute_merge(*, sft_receipt_path: Path, m2prime_root: Path,
                  run_root: Path) -> dict[str, Any]:
    inputs = validate_merge_inputs(sft_receipt_path=sft_receipt_path,
                                   m2prime_root=m2prime_root, run_root=run_root)
    import torch
    if torch.cuda.is_initialized():
        raise RuntimeError("CUDA initialized before Task98 CPU merge")
    from peft import PeftModel
    from transformers import AutoConfig, AutoModelForCausalLM, AutoTokenizer

    staging = run_root / "merge_staging"
    staging.mkdir(mode=0o700, parents=False, exist_ok=False)
    started = time.monotonic()
    base = AutoModelForCausalLM.from_pretrained(
        str(M0_ROOT), local_files_only=True, trust_remote_code=False,
        torch_dtype=torch.bfloat16, low_cpu_mem_usage=True,
        device_map={"": "cpu"})
    before_parameters = {
        name: _tensor_digest(parameter, torch)
        for name, parameter in base.named_parameters()
    }
    parameter_shapes = {name: tuple(parameter.shape) for name, parameter in base.named_parameters()}
    adapted = PeftModel.from_pretrained(
        base, inputs["adapter_root"], is_trainable=False,
        local_files_only=True)
    merged = adapted.merge_and_unload(safe_merge=True)
    if torch.cuda.is_initialized():
        raise RuntimeError("CUDA initialized during Task98 merge")
    after_parameters = {
        name: _tensor_digest(parameter, torch)
        for name, parameter in merged.named_parameters()
    }
    parameter_change = parameter_change_summary(before_parameters, after_parameters, parameter_shapes)
    if parameter_change["changed_parameter_count"] <= 0 or parameter_change["changed_parameter_elements"] <= 0:
        raise RuntimeError("Task98 SFT merge produced no changed M0 parameters")
    merged.save_pretrained(str(staging), safe_serialization=True, max_shard_size="2500MB")
    # SFT did not change the vocabulary, chat template, or generation policy.
    # Copy the byte-frozen M0 support files so model/tokenizer identity is exact.
    weight_index = "model.safetensors.index.json"
    for source in sorted(M0_ROOT.iterdir()):
        if source.is_file() and source.suffix != ".safetensors" and source.name != weight_index:
            shutil.copy2(source, staging / source.name)
    shard_inventory = verify_seven_shard_index(staging)
    config = AutoConfig.from_pretrained(str(staging), local_files_only=True,
                                        trust_remote_code=False)
    if config.model_type != "qwen3":
        raise RuntimeError("Task98 M2' merged config is not Qwen3")
    identity = artifact_tree_identity(staging)
    if identity["tree_sha256"] == inputs["m0_task98_tree"]["tree_sha256"] or not any(
            row["path"].endswith(".safetensors") for row in identity["files"]):
        raise RuntimeError("Task98 M2' merge is byte-identical to M0 or lacks safetensors")
    del config, merged, adapted, base
    gc.collect()
    # Structural loadability is checked on CPU before publication; no generation/forward is run.
    model = AutoModelForCausalLM.from_pretrained(
        str(staging), local_files_only=True, trust_remote_code=False,
        torch_dtype=torch.bfloat16, low_cpu_mem_usage=True,
        device_map={"": "cpu"})
    structural = {"model_type": model.config.model_type,
                  "parameter_count": sum(parameter.numel() for parameter in model.parameters()),
                  "cuda_initialized": torch.cuda.is_initialized()}
    del model
    gc.collect()
    if structural["model_type"] != "qwen3" or structural["cuda_initialized"]:
        raise RuntimeError("Task98 M2' CPU structural load check failed")

    m2prime_root.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
    os.rename(staging, m2prime_root)
    dfd = os.open(m2prime_root.parent, os.O_RDONLY)
    try:
        os.fsync(dfd)
    finally:
        os.close(dfd)
    final_identity = artifact_tree_identity(m2prime_root)
    sft_receipt = json.loads(sft_receipt_path.read_text(encoding="utf-8"))
    receipt = {
        "schema": "task98_m2prime_merge_receipt_v1",
        "status": "TASK98_M2_PRIME_MERGE_COMPLETE",
        "merge_executor_sha256": sha256_file(Path(__file__).resolve()),
        "training_claim_sha256": os.environ["TASK98_PROD_TRAIN_CLAIM_SHA256"],
        "sft_receipt_sha256": canonical_sha(sft_receipt),
        "base_model_tree_sha256": M0_TREE_SHA256,
        "base_model_receipt_sha256": M0_RECEIPT_SHA256,
        "dataset_sha256": sft_receipt["dataset_sha256"],
        "task98_sft_config_sha256": inputs["sft_config_sha256"],
        "m2prime_model_root": str(m2prime_root.resolve()),
        "m2prime_tree_hash_algorithm": final_identity["algorithm"],
        "m2prime_tree_sha256": final_identity["tree_sha256"],
        "m2prime_config_sha256": sha256_file(m2prime_root / "config.json"),
        "m0_tree_differs_from_m2prime": True,
        "m2prime_files": final_identity["files"],
        "m2prime_bytes": final_identity["bytes"],
        "seven_shard_index": shard_inventory,
        "parameter_change_vs_m0": parameter_change,
        "cpu_structural_load": structural,
        "elapsed_seconds": time.monotonic() - started,
        "model_loads": 2, "adapter_loads": 1, "merge_operations": 1,
        "forward_calls": 0, "generation": 0, "optimizer_updates": 0,
        "cuda_initialized": False, "endpoint_evaluations": 0,
    }
    receipt_path = run_root / "TASK98_M2_PRIME_MERGE_RECEIPT.json"
    receipt_sha = _write_exclusive(receipt_path, receipt)
    return {"status": receipt["status"], "receipt_path": str(receipt_path),
            "receipt_file_sha256": receipt_sha, "receipt_canonical_sha256": canonical_sha(receipt),
            "m2prime_tree_sha256": final_identity["tree_sha256"],
            "m2prime_config_sha256": receipt["m2prime_config_sha256"]}


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--mode", choices=("preflight", "execute"), required=True)
    parser.add_argument("--sft-receipt", type=Path, required=True)
    parser.add_argument("--m2prime-root", type=Path, required=True)
    parser.add_argument("--run-root", type=Path, required=True)
    args = parser.parse_args()
    if args.mode == "preflight":
        result = validate_merge_inputs(sft_receipt_path=args.sft_receipt,
                                       m2prime_root=args.m2prime_root,
                                       run_root=args.run_root, require_claim=False)
        result.pop("m0", None)
        print(json.dumps(result, sort_keys=True, indent=2))
        return
    print(json.dumps(execute_merge(sft_receipt_path=args.sft_receipt,
                                   m2prime_root=args.m2prime_root,
                                   run_root=args.run_root), sort_keys=True, indent=2))


if __name__ == "__main__":
    main()
