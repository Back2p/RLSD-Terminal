#!/usr/bin/env python3
"""Task98 CPU-only M0 + LoRA adapter merge stage executor.

Import/preflight are model-free. The real PEFT merge worker requires the same
new atomic claim as SFT and a CPU-only process. It never creates claims,
reuses an output tree, or resumes a partial merge.
"""
from __future__ import annotations

import hashlib
import json
import math
import os
from pathlib import Path
import shutil
import sys
from typing import Any, Mapping

HERE = Path(__file__).resolve().parent
HANDOFF = HERE.parents[1]
for _root in (str(HERE), str(HANDOFF / "task98" / "runtime")):
    if _root not in sys.path:
        sys.path.insert(0, _root)

from task98_executor_common import (  # noqa: E402
    canonical_sha, read_json, reject_symlink_components, sha256_file, validate_training_claim,
    write_json_exclusive,
)
from task98_identity import (  # noqa: E402
    M0_CONFIG_SHA256, M0_RECEIPT_SHA256, M0_TREE_SHA256,
    validate_task98_sft_config,
)
from task98_provenance import (  # noqa: E402
    MERGE_COMPLETE, artifact_tree_identity,
    build_m2prime_receipt,
)
from task98_sft_executor import (  # noqa: E402
    SFT_RECEIPT_NAME, SFT_STATUS, SFTPaths,
    validate_sft_completion_receipt, validate_sft_inputs,
)

MERGE_RECEIPT_NAME = "TASK98_M2_PRIME_MERGE_RECEIPT.json"
M2PRIME_RECEIPT_NAME = "TASK98_M2_PRIME_RECEIPT.json"
STAGING_DIRNAME = ".m2_prime.merge_staging"
PUBLISH_LOCK_NAME = ".task98_m2prime_publish.lock"
EXPECTED_MODEL_TYPE = "qwen3"


def _within(child: Path, parent: Path) -> bool:
    try:
        child.resolve(strict=False).relative_to(parent.resolve(strict=False))
        return True
    except ValueError:
        return False


def _sft_receipt_path(run_root: Path, supplied: Path | None) -> Path:
    expected = Path(run_root) / SFT_RECEIPT_NAME
    if supplied is not None and Path(supplied).resolve(strict=False) != expected.resolve(strict=False):
        raise ValueError("Task98 Merge must consume the SFT receipt from this exact run root")
    return expected


def validate_sft_merge_source(*, sft_receipt: Mapping[str, Any], run_root: Path,
                              start_receipt: Mapping[str, Any],
                              start_receipt_sha256: str,
                              expected_bindings: Mapping[str, Any],
                              expected_m0_root: Path,
                              task98_sft_config_sha256: str) -> dict[str, Any]:
    """Validate the exact adapter, parent, claim and run-start binding before merge."""
    validate_sft_completion_receipt(
        sft_receipt, task98_sft_config_sha256=task98_sft_config_sha256)
    if sft_receipt.get("training_claim_sha256") != start_receipt.get("claim_sha256"):
        raise ValueError("Task98 SFT receipt is not bound to this run's consumed training claim")
    if sft_receipt.get("run_started_sha256") != start_receipt_sha256:
        raise ValueError("Task98 SFT receipt does not bind the exact run-start receipt")
    if sft_receipt.get("source_commit_sha") != start_receipt.get("source_commit_sha"):
        raise ValueError("Task98 SFT receipt source commit differs from the run-start receipt")
    if (start_receipt.get("claim_id") != sft_receipt.get("claim_id")
            or start_receipt.get("bindings") != dict(expected_bindings)):
        raise ValueError("Task98 SFT receipt or run-start receipt has a mismatched claim/binding")

    root = reject_symlink_components(Path(run_root), "Task98 Merge run root")
    adapter_root = reject_symlink_components(
        Path(str(sft_receipt.get("adapter_root", ""))), "Task98 SFT adapter")
    expected_adapter_root = root / "adapter"
    if adapter_root != expected_adapter_root:
        raise ValueError("Task98 Merge adapter path is not the adapter produced under this run root")
    adapter_config = read_json(adapter_root / "adapter_config.json", "Task98 PEFT adapter config")
    lora_config = adapter_config.get("peft_config", adapter_config)
    if isinstance(lora_config, list):
        if len(lora_config) != 1 or not isinstance(lora_config[0], Mapping):
            raise ValueError("Task98 adapter must contain exactly one LoRA config")
        lora_config = lora_config[0]
    target_modules = lora_config.get("target_modules")
    if isinstance(target_modules, (list, tuple)):
        target_modules = set(target_modules)
    if (str(lora_config.get("peft_type", "")).upper() != "LORA"
            or str(lora_config.get("task_type", "")).upper() not in {"CAUSAL_LM", "TASKTYPE.CAUSAL_LM"}
            or lora_config.get("r") != 8
            or lora_config.get("lora_alpha") != 16
            or float(lora_config.get("lora_dropout", -1)) != 0.0
            or target_modules != {"q_proj", "k_proj", "v_proj", "o_proj"}):
        raise ValueError("Task98 adapter config differs from the frozen LoRA contract")
    configured_base = lora_config.get("base_model_name_or_path")
    if configured_base not in (None, ""):
        canonical_m0_root = str(Path(expected_m0_root).resolve(strict=True))
        if configured_base != canonical_m0_root:
            raise ValueError("Task98 adapter config names a parent other than frozen M0")
    return dict(sft_receipt)


def validate_merge_inputs(*, paths: SFTPaths, sft_receipt_path: Path | None = None,
                          require_claim: bool = False) -> dict[str, Any]:
    """Re-verify actual frozen inputs, the SFT adapter and exact M2' destination."""
    record = validate_sft_inputs(paths, require_claim_absent=False,
                                 require_run_root_absent=False)
    run_root = reject_symlink_components(Path(paths.run_root), "Task98 Merge run root")
    if not run_root.is_dir() or (run_root.stat().st_mode & 0o077):
        raise ValueError("Task98 Merge requires the existing real SFT run root")
    start_path = run_root / "TASK98_RUN_STARTED.json"
    reject_symlink_components(start_path, "Task98 run-start receipt")
    if not start_path.is_file():
        raise ValueError("Task98 Merge requires the SFT run-start receipt")
    start_receipt = read_json(start_path, "Task98 run-start receipt")
    if start_receipt.get("status") != "TASK98_RUN_STARTED":
        raise ValueError("Task98 Merge run-start receipt status mismatch")

    receipt_path = _sft_receipt_path(run_root, sft_receipt_path)
    reject_symlink_components(receipt_path, "Task98 SFT completion receipt")
    if not receipt_path.is_file():
        raise FileNotFoundError("Task98 Merge SFT completion receipt is missing")
    sft_receipt = read_json(receipt_path, "Task98 SFT completion receipt")
    config_identity = validate_task98_sft_config(paths.task98_sft_config)
    validate_sft_merge_source(
        sft_receipt=sft_receipt, run_root=run_root,
        start_receipt=start_receipt,
        start_receipt_sha256=sha256_file(start_path),
        expected_bindings=record["bindings"],
        expected_m0_root=Path(record["paths"]["m0_root"]),
        task98_sft_config_sha256=config_identity["config_sha256"],
    )

    output_root = run_root / "models" / "m2_prime"
    if not _within(output_root, run_root):
        raise ValueError("Task98 M2' output must remain inside the unique Task98 run root")
    staging = run_root / STAGING_DIRNAME
    if output_root.exists() or output_root.is_symlink():
        raise FileExistsError("Task98 M2' output exists; no overwrite, resume or retry")
    if staging.exists() or staging.is_symlink():
        raise FileExistsError("Task98 M2' staging exists; preserve it and do not retry")
    for marker in (MERGE_RECEIPT_NAME, M2PRIME_RECEIPT_NAME, PUBLISH_LOCK_NAME):
        target = run_root / marker
        if target.exists() or target.is_symlink():
            raise FileExistsError(f"Task98 merge receipt already exists; no overwrite: {marker}")

    claim_info = None
    if require_claim:
        claim_info = validate_training_claim(
            paths.claim_path, run_root=run_root,
            expected_binding=record["bindings"],
        )
        if claim_info["claim_sha256"] != sft_receipt.get("training_claim_sha256"):
            raise ValueError("Task98 Merge claim differs from the claim that produced the SFT adapter")
    return {
        "schema": "task98_merge_preflight_v1",
        "status": "TASK98_MERGE_INPUTS_PASS",
        "sft_receipt": sft_receipt,
        "sft_receipt_sha256": sha256_file(receipt_path),
        "sft_receipt_canonical_sha256": canonical_sha(sft_receipt),
        "m0_identity": record["m0_identity"],
        "m0_root": record["paths"]["m0_root"],
        "adapter_root": sft_receipt["adapter_root"],
        "adapter_tree_sha256": sft_receipt["adapter_tree_sha256"],
        "task98_sft_config_sha256": config_identity["config_sha256"],
        "run_root": str(run_root.resolve(strict=True)),
        "sft_receipt_path": str(receipt_path.resolve(strict=True)),
        "m2prime_root": str(output_root.resolve(strict=False)),
        "staging_root": str(staging.resolve(strict=False)),
        "bindings": record["bindings"],
        "claim_sha256": claim_info["claim_sha256"] if claim_info else None,
        "claim_created": False,
        "model_loads": 0,
        "merge_operations": 0,
        "cuda_initialized": False,
    }


def validate_model_output_tree(root: Path) -> dict[str, Any]:
    """Check HF config and safetensors index without loading model weights."""
    identity = artifact_tree_identity(root)
    model_root = Path(root)
    config_path = model_root / "config.json"
    if config_path.is_symlink() or not config_path.is_file():
        raise ValueError("Task98 M2' config.json is missing or indirect")
    config = read_json(config_path, "Task98 M2' config.json")
    if config.get("model_type") != EXPECTED_MODEL_TYPE:
        raise ValueError("Task98 M2' config model_type is not Qwen3")
    shard_paths = {path.name for path in model_root.glob("*.safetensors") if path.is_file() and not path.is_symlink()}
    if not shard_paths:
        raise ValueError("Task98 M2' has no regular safetensors weight shard")
    index_path = model_root / "model.safetensors.index.json"
    if index_path.exists() or index_path.is_symlink():
        if index_path.is_symlink() or not index_path.is_file():
            raise ValueError("Task98 M2' safetensors index must be a regular file")
        index = read_json(index_path, "Task98 M2' safetensors index")
        weight_map = index.get("weight_map")
        if not isinstance(weight_map, dict) or not weight_map:
            raise ValueError("Task98 M2' safetensors index has an empty weight_map")
        indexed = set(weight_map.values())
        if not indexed.issubset(shard_paths) or indexed != shard_paths:
            raise ValueError("Task98 M2' shard index and on-disk safetensors set differ")
    elif len(shard_paths) != 1:
        raise ValueError("Task98 multi-shard model has no safetensors index")
    return {**identity, "config_sha256": sha256_file(config_path),
            "shard_count": len(shard_paths), "indexed": index_path.is_file()}


def _parameter_inventory(model: Any, torch: Any) -> tuple[dict[str, str], dict[str, tuple[int, ...]]]:
    digests: dict[str, str] = {}
    shapes: dict[str, tuple[int, ...]] = {}
    for name, parameter in sorted(model.named_parameters(), key=lambda item: item[0]):
        value = parameter.detach().to(device="cpu").contiguous()
        payload = (value.view(torch.uint16).numpy().tobytes()
                   if value.dtype == torch.bfloat16 else value.numpy().tobytes())
        digests[name] = hashlib.sha256(str(value.dtype).encode("ascii") + b"\0" + payload).hexdigest()
        shapes[name] = tuple(value.shape)
    return digests, shapes


def parameter_change_summary(before: Mapping[str, str], after: Mapping[str, str],
                             shapes: Mapping[str, tuple[int, ...]]) -> dict[str, Any]:
    if set(before) != set(after) or set(before) != set(shapes):
        raise ValueError("Task98 merge changed the M0 parameter-name/shape inventory")
    changed = sorted(name for name in before if before[name] != after[name])
    return {
        "parameter_count": len(before),
        "changed_parameter_count": len(changed),
        "changed_parameter_elements": sum(math.prod(shapes[name]) for name in changed),
        "changed_parameter_names_sha256": hashlib.sha256("\n".join(changed).encode()).hexdigest(),
    }


def _real_peft_merge_backend(plan: Mapping[str, Any]) -> dict[str, Any]:
    """Actual production backend. Not called by Task109 qualification/tests."""
    import gc
    import torch
    from peft import PeftModel
    from transformers import AutoConfig, AutoModelForCausalLM

    if os.environ.get("CUDA_VISIBLE_DEVICES") != "":
        raise PermissionError("Task98 M2' merge must run in an isolated CPU-only process")
    if torch.cuda.is_initialized():
        raise RuntimeError("CUDA was initialized before Task98 CPU merge")
    m0_root = Path(plan["m0_root"])
    adapter_root = Path(plan["adapter_root"])
    staging = Path(plan["staging_root"])
    staging.mkdir(mode=0o700, parents=False, exist_ok=False)
    base = AutoModelForCausalLM.from_pretrained(
        str(m0_root), local_files_only=True, trust_remote_code=False,
        torch_dtype=torch.bfloat16, low_cpu_mem_usage=True, device_map={"": "cpu"})
    before, shapes = _parameter_inventory(base, torch)
    adapted = PeftModel.from_pretrained(
        base, str(adapter_root), is_trainable=False, local_files_only=True)
    merged = adapted.merge_and_unload(safe_merge=True)
    if torch.cuda.is_initialized():
        raise RuntimeError("CUDA initialized during Task98 M2' merge")
    after, after_shapes = _parameter_inventory(merged, torch)
    changes = parameter_change_summary(before, after, shapes)
    if shapes != after_shapes or changes["changed_parameter_count"] <= 0:
        raise RuntimeError("Task98 M2' has no valid nonzero parameter change from M0")
    merged.save_pretrained(str(staging), safe_serialization=True,
                           max_shard_size="2500MB")
    for source in sorted(m0_root.iterdir()):
        if source.is_symlink():
            raise ValueError("Task98 M0 contains a symlink during merge")
        if (source.is_file() and source.suffix != ".safetensors"
                and source.name != "model.safetensors.index.json"):
            shutil.copy2(source, staging / source.name)
    shard_info = validate_model_output_tree(staging)
    config = AutoConfig.from_pretrained(str(staging), local_files_only=True,
                                        trust_remote_code=False)
    if config.model_type != EXPECTED_MODEL_TYPE:
        raise RuntimeError("Task98 merged config is not Qwen3")
    del config, merged, adapted, base
    gc.collect()
    # Structural loadability check only; no forward, generation, or evaluation.
    check_model = AutoModelForCausalLM.from_pretrained(
        str(staging), local_files_only=True, trust_remote_code=False,
        torch_dtype=torch.bfloat16, low_cpu_mem_usage=True, device_map={"": "cpu"})
    structural = {
        "model_type": check_model.config.model_type,
        "parameter_count": sum(parameter.numel() for parameter in check_model.parameters()),
        "cuda_initialized": torch.cuda.is_initialized(),
        "forward_calls": 0,
        "generation_calls": 0,
    }
    del check_model
    gc.collect()
    if structural["model_type"] != EXPECTED_MODEL_TYPE or structural["parameter_count"] <= 0:
        raise RuntimeError("Task98 M2' CPU structural load failed")
    if structural["cuda_initialized"]:
        raise RuntimeError("Task98 M2' CPU structural load initialized CUDA")
    return {"parameter_change_vs_m0": changes, "shard_info": shard_info,
            "cpu_structural_load": structural}


def _publish_merge_receipts(*, plan: Mapping[str, Any], claim_info: Mapping[str, Any],
                            backend_result: Mapping[str, Any]) -> dict[str, Any]:
    run_root = reject_symlink_components(Path(plan["run_root"]), "Task98 merge run root")
    m2prime_root = reject_symlink_components(
        Path(plan["m2prime_root"]), "Task98 M2' output", allow_missing=True)
    staging = reject_symlink_components(
        Path(plan["staging_root"]), "Task98 M2' staging", allow_missing=True)
    if m2prime_root != run_root / "models" / "m2_prime" or staging != run_root / STAGING_DIRNAME:
        raise ValueError("Task98 merge publication paths differ from the fixed run-root contract")
    claim_sha = str(claim_info.get("claim_sha256", ""))
    source_commit = str(claim_info.get("source_commit_sha", ""))
    if (len(claim_sha) != 64 or any(c not in "0123456789abcdef" for c in claim_sha)
            or len(source_commit) != 40
            or any(c not in "0123456789abcdef" for c in source_commit)):
        raise ValueError("Task98 merge publication lacks a valid one-shot claim/source identity")
    changes = backend_result.get("parameter_change_vs_m0")
    if (not isinstance(changes, Mapping)
            or type(changes.get("parameter_count")) is not int
            or type(changes.get("changed_parameter_count")) is not int
            or type(changes.get("changed_parameter_elements")) is not int
            or changes["parameter_count"] <= 0
            or changes["changed_parameter_count"] <= 0
            or changes["changed_parameter_count"] > changes["parameter_count"]
            or changes["changed_parameter_elements"] <= 0):
        raise ValueError("Task98 merge lacks proof of a nonzero parameter change from M0")
    structural = backend_result.get("cpu_structural_load")
    if (not isinstance(structural, Mapping)
            or structural.get("model_type") != EXPECTED_MODEL_TYPE
            or type(structural.get("parameter_count")) is not int
            or structural.get("parameter_count", 0) <= 0
            or structural.get("cuda_initialized") is not False
            or structural.get("forward_calls") != 0
            or structural.get("generation_calls") != 0):
        raise ValueError("Task98 merge lacks valid CPU-only structural-load evidence")
    if m2prime_root.exists() or m2prime_root.is_symlink():
        raise FileExistsError("Task98 M2' output appeared during merge; preserve and stop")
    tree = validate_model_output_tree(staging)
    if tree["config_sha256"] != M0_CONFIG_SHA256:
        raise ValueError("Task98 merged config differs from the frozen M0/Qwen3 config")
    reject_symlink_components(m2prime_root.parent, "Task98 M2' output parent", allow_missing=True)
    m2prime_root.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
    reject_symlink_components(m2prime_root.parent, "Task98 M2' output parent")
    write_json_exclusive(m2prime_root.parent / PUBLISH_LOCK_NAME, {
        "schema": "task98_m2prime_publication_lock_v1",
        "run_root": str(run_root.resolve(strict=True)),
        "staging_root": str(staging),
        "output_root": str(m2prime_root),
        "training_claim_sha256": claim_sha,
    })
    if m2prime_root.exists() or m2prime_root.is_symlink():
        raise FileExistsError("Task98 M2' output appeared during publication; preserve state and stop")
    os.rename(staging, m2prime_root)
    directory_fd = os.open(m2prime_root.parent, os.O_RDONLY)
    try:
        os.fsync(directory_fd)
    finally:
        os.close(directory_fd)
    final_tree = validate_model_output_tree(m2prime_root)
    sft_receipt = plan["sft_receipt"]
    merge_receipt = {
        "schema": "task98_m2prime_merge_receipt_v1",
        "status": MERGE_COMPLETE,
        "source_commit_sha": source_commit,
        "merge_executor_sha256": sha256_file(Path(__file__).resolve()),
        "training_claim_sha256": claim_sha,
        "sft_receipt_sha256": canonical_sha(sft_receipt),
        "base_model_tree_sha256": M0_TREE_SHA256,
        "base_model_receipt_sha256": M0_RECEIPT_SHA256,
        "dataset_sha256": sft_receipt["dataset_sha256"],
        "task98_sft_config_sha256": plan["task98_sft_config_sha256"],
        "m2prime_model_root": str(m2prime_root.resolve(strict=True)),
        "m2prime_tree_hash_algorithm": final_tree["algorithm"],
        "m2prime_tree_sha256": final_tree["tree_sha256"],
        "m2prime_config_sha256": final_tree["config_sha256"],
        "m2prime_files": final_tree["files"],
        "m2prime_bytes": final_tree["bytes"],
        "weight_shards": {"count": final_tree["shard_count"],
                           "indexed": final_tree["indexed"]},
        "parameter_change_vs_m0": dict(changes),
        "cpu_structural_load": dict(structural),
        "model_loads": 2,
        "adapter_loads": 1,
        "merge_operations": 1,
        "optimizer_updates": 0,
        "generation": 0,
        "evaluation": 0,
        "cuda_initialized": False,
    }
    merge_receipt_path = run_root / MERGE_RECEIPT_NAME
    merge_file_sha = write_json_exclusive(merge_receipt_path, merge_receipt)
    m2prime_receipt = build_m2prime_receipt(
        sft_receipt, merge_receipt,
        task98_sft_config_sha256=plan["task98_sft_config_sha256"],
    )
    m2prime_receipt["source_commit_sha"] = claim_info["source_commit_sha"]
    m2prime_receipt["training_claim_sha256"] = claim_info["claim_sha256"]
    m2prime_receipt["merge_receipt_path"] = str(merge_receipt_path.resolve(strict=True))
    m2prime_receipt["merge_receipt_file_sha256"] = merge_file_sha
    m2prime_receipt["cpu_structural_load"] = dict(backend_result["cpu_structural_load"])
    m2prime_receipt_path = run_root / M2PRIME_RECEIPT_NAME
    m2prime_file_sha = write_json_exclusive(m2prime_receipt_path, m2prime_receipt)
    return {"status": "TASK98_M2_PRIME_MERGE_COMPLETE",
            "merge_receipt_path": str(merge_receipt_path),
            "merge_receipt_sha256": merge_file_sha,
            "m2prime_receipt_path": str(m2prime_receipt_path),
            "m2prime_receipt_sha256": m2prime_file_sha,
            "m2prime_tree_sha256": final_tree["tree_sha256"],
            "m2prime_config_sha256": final_tree["config_sha256"]}


def _run_merge_pipeline_for_synthetic_backend(
    plan: Mapping[str, Any], *, backend: Any, claim_info: Mapping[str, Any],
) -> dict[str, Any]:
    """Shared publication path used by a temporary synthetic CPU test backend.

    This helper is not a production authorization or dispatcher. Production
    enters through ``execute_merge_worker`` after validating the real claim.
    """
    result = backend(plan)
    if not isinstance(result, Mapping):
        raise TypeError("Task98 Merge backend must return structured evidence")
    return _publish_merge_receipts(plan=plan, claim_info=claim_info,
                                   backend_result=result)


def execute_merge_worker(*, paths: SFTPaths, sft_receipt_path: Path | None = None) -> dict[str, Any]:
    """Run one CPU PEFT merge, requiring the exact separately-authorized claim."""
    if os.environ.get("CUDA_VISIBLE_DEVICES") != "":
        raise PermissionError("Task98 Merge worker requires CUDA_VISIBLE_DEVICES to be empty")
    plan = validate_merge_inputs(paths=paths, sft_receipt_path=sft_receipt_path,
                                 require_claim=True)
    claim_info = validate_training_claim(
        paths.claim_path, run_root=paths.run_root,
        expected_binding=plan["bindings"],
    )
    import torch
    if torch.cuda.is_initialized():
        raise RuntimeError("CUDA was initialized before Task98 Merge worker")
    backend_result = _real_peft_merge_backend(plan)
    if torch.cuda.is_initialized():
        raise RuntimeError("CUDA initialized during Task98 Merge worker")
    return _publish_merge_receipts(plan=plan, claim_info=claim_info,
                                   backend_result=backend_result)
