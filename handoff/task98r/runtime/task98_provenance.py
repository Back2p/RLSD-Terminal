"""Synthetic-testable Task98 SFT -> M2' -> GRPO identity contracts.

No production weights are loaded, merged, or written by this module.
"""
from __future__ import annotations

import hashlib
import json
import os
from pathlib import Path
from typing import Any, Mapping

from task98_identity import (
    DATASET_SHA256, MANIFEST_SHA256, M0_CONFIG_SHA256, M0_RECEIPT_SHA256,
    M0_TREE_SHA256, sha256_file, verify_m0_tree,
)

SFT_COMPLETE = "TASK98_SFT_COMPLETE"
MERGE_COMPLETE = "TASK98_M2_PRIME_MERGE_COMPLETE"
M2PRIME_RECEIPT = "TASK98_M2_PRIME_RECEIPT_V1"
TASK98_TRAIN_AUTH = "TASK98_TRAINING_MODEL_CALL_AUTHORIZED"
TREE_HASH_ALGORITHM = "task98_sorted_sha256_file_inventory_v1"


def canonical_bytes(value: Any) -> bytes:
    return (json.dumps(value, sort_keys=True, separators=(",", ":"),
                       ensure_ascii=False) + "\n").encode("utf-8")


def canonical_sha(value: Any) -> str:
    return hashlib.sha256(canonical_bytes(value).rstrip(b"\n")).hexdigest()


def _sha(value: Any, field: str) -> str:
    result = str(value.get(field, ""))
    if len(result) != 64 or any(ch not in "0123456789abcdef" for ch in result):
        raise ValueError(f"invalid SHA256 field: {field}")
    return result


def artifact_tree_identity(root: Path) -> dict[str, Any]:
    """Hash every regular file under a model/adapter tree, rejecting symlinks.

    The Task98 tree identity is SHA256 over canonical JSON for sorted
    ``{path,size_bytes,sha256}`` rows. It is intentionally distinct from the
    inherited M0 inventory format and must be emitted by a future Task98
    exporter before that artifact can be admitted to GRPO.
    """
    target = Path(root)
    if target.is_symlink() or not target.is_dir():
        raise ValueError("Task98 artifact root must be a real directory")
    rows = []
    for path in sorted(target.rglob("*")):
        if path.is_symlink():
            raise ValueError(f"Task98 artifact tree contains a symlink: {path}")
        if path.is_file():
            rows.append({
                "path": path.relative_to(target).as_posix(),
                "size_bytes": path.stat().st_size,
                "sha256": sha256_file(path),
            })
    if not rows:
        raise ValueError("Task98 artifact tree contains no files")
    return {
        "algorithm": TREE_HASH_ALGORITHM,
        "tree_sha256": canonical_sha(rows),
        "files": rows,
        "bytes": sum(row["size_bytes"] for row in rows),
    }


def verify_m2prime_artifact(model_root: Path, *, expected_tree_sha256: str,
                            expected_config_sha256: str) -> dict[str, Any]:
    """Re-hash an exact M2' tree before GRPO initialization; never load weights."""
    root = Path(model_root)
    if not root.is_absolute() or root.is_symlink() or not root.is_dir():
        raise ValueError("Task98 M2' model root is missing or indirect")
    normalized = str(root.resolve()).casefold()
    components = {part.casefold() for part in root.resolve().parts}
    if "m2_terminal_sft_recovery03" in normalized:
        raise ValueError("Task98 GRPO may not use the old Task86 M2 path")
    if "sft_candidate1_qwen3_8b_merged_seed17" in normalized or "m0" in components:
        raise ValueError("Task98 GRPO may not fall back to M0")
    if "task86_m3" in normalized or "m3" in components or any(part.startswith("m3_") for part in components):
        raise ValueError("Task98 GRPO may not use an M3 model path")
    identity = artifact_tree_identity(root)
    actual_config = root / "config.json"
    if actual_config.is_symlink() or not actual_config.is_file():
        raise ValueError("Task98 M2' config.json is missing or indirect")
    config_sha = sha256_file(actual_config)
    if identity["tree_sha256"] != expected_tree_sha256:
        raise ValueError("Task98 M2' on-disk tree differs from the merge receipt")
    if config_sha != expected_config_sha256 or config_sha != M0_CONFIG_SHA256:
        raise ValueError("Task98 M2' on-disk model config differs from frozen Qwen3-8B")
    return {**identity, "config_sha256": config_sha, "model_root": str(root.resolve())}


def validate_sft_receipt(receipt: Mapping[str, Any], *, task98_sft_config_sha256: str,
                          require_training_complete: bool = True) -> dict[str, Any]:
    expected_status = SFT_COMPLETE if require_training_complete else "TASK98_SFT_ARTIFACT_CONTRACT"
    if receipt.get("status") != expected_status:
        raise ValueError("Task98 SFT receipt status mismatch")
    if receipt.get("base_model_tree_sha256") != M0_TREE_SHA256:
        raise ValueError("Task98 SFT receipt is not bound to frozen M0")
    if receipt.get("base_model_receipt_sha256") != M0_RECEIPT_SHA256:
        raise ValueError("Task98 SFT receipt has the wrong M0 receipt")
    if receipt.get("base_model_config_sha256") != M0_CONFIG_SHA256:
        raise ValueError("Task98 SFT receipt has the wrong M0 config")
    if receipt.get("dataset_sha256") != DATASET_SHA256 or receipt.get("data_manifest_sha256") != MANIFEST_SHA256:
        raise ValueError("Task98 SFT receipt is not bound to the frozen expanded dataset")
    if receipt.get("task98_sft_config_sha256") != task98_sft_config_sha256:
        raise ValueError("Task98 SFT receipt config hash mismatch")
    if require_training_complete:
        for key, expected in (("real_action_examples", 265), ("unique_rollouts", 48),
                              ("task_coverage", 10), ("padding_rows", 7)):
            if int(receipt.get(key, -1)) != expected:
                raise ValueError(f"Task98 SFT receipt count mismatch: {key}")
        if int(receipt.get("optimizer_updates", -1)) <= 0:
            raise ValueError("Task98 SFT receipt has no derived optimizer update count")
        if receipt.get("optimizer_update_source") != "installed_Transformers_Trainer_resolution":
            raise ValueError("Task98 SFT update count lacks Trainer-resolved provenance")
    adapter_tree_sha = _sha(receipt, "adapter_tree_sha256")
    if receipt.get("adapter_tree_hash_algorithm") != TREE_HASH_ALGORITHM:
        raise ValueError("Task98 SFT adapter tree hash algorithm is not pinned")
    adapter_root = Path(str(receipt.get("adapter_root", "")))
    adapter_identity = artifact_tree_identity(adapter_root)
    if adapter_identity["tree_sha256"] != adapter_tree_sha:
        raise ValueError("Task98 SFT adapter files differ from the SFT receipt")
    return dict(receipt)


def build_m2prime_receipt(sft_receipt: Mapping[str, Any], merge_receipt: Mapping[str, Any], *,
                          task98_sft_config_sha256: str) -> dict[str, Any]:
    """Validate a future merge receipt and assemble M2' provenance only."""
    sft = validate_sft_receipt(sft_receipt, task98_sft_config_sha256=task98_sft_config_sha256)
    if merge_receipt.get("status") != MERGE_COMPLETE:
        raise ValueError("Task98 production M2' merge receipt is missing or invalid")
    expected_sft_receipt_sha = canonical_sha(sft)
    if merge_receipt.get("sft_receipt_sha256") != expected_sft_receipt_sha:
        raise ValueError("Task98 merge receipt does not bind the exact SFT receipt")
    if merge_receipt.get("base_model_tree_sha256") != M0_TREE_SHA256:
        raise ValueError("Task98 merge receipt does not start from frozen M0")
    if merge_receipt.get("dataset_sha256") != DATASET_SHA256:
        raise ValueError("Task98 merge receipt has a wrong dataset identity")
    if merge_receipt.get("task98_sft_config_sha256") != task98_sft_config_sha256:
        raise ValueError("Task98 merge receipt config hash mismatch")
    output_tree_sha = _sha(merge_receipt, "m2prime_tree_sha256")
    output_config_sha = _sha(merge_receipt, "m2prime_config_sha256")
    if output_config_sha != M0_CONFIG_SHA256:
        raise ValueError("Task98 M2' model config differs from the frozen Qwen3-8B config")
    if merge_receipt.get("m2prime_tree_hash_algorithm") != TREE_HASH_ALGORITHM:
        raise ValueError("Task98 merge receipt uses an unknown M2' tree hash algorithm")
    model_root = str(merge_receipt.get("m2prime_model_root", ""))
    if not model_root:
        raise ValueError("Task98 M2' merge receipt lacks a model root")
    model_identity = verify_m2prime_artifact(
        Path(model_root), expected_tree_sha256=output_tree_sha,
        expected_config_sha256=output_config_sha,
    )
    return {
        "schema": M2PRIME_RECEIPT,
        "status": "TASK98_M2_PRIME_PROVENANCE_VERIFIED",
        "model_role": "TASK98_M2_PRIME",
        "m2prime_model_root": model_identity["model_root"],
        "m2prime_tree_sha256": output_tree_sha,
        "m2prime_config_sha256": output_config_sha,
        "m2prime_tree_hash_algorithm": TREE_HASH_ALGORITHM,
        "sft_receipt_sha256": expected_sft_receipt_sha,
        "merge_receipt_sha256": canonical_sha(dict(merge_receipt)),
        "base_model_tree_sha256": M0_TREE_SHA256,
        "base_model_receipt_sha256": M0_RECEIPT_SHA256,
        "base_model_config_sha256": M0_CONFIG_SHA256,
        "dataset_sha256": DATASET_SHA256,
        "data_manifest_sha256": MANIFEST_SHA256,
        "task98_sft_config_sha256": task98_sft_config_sha256,
        "sft_optimizer_updates": int(sft["optimizer_updates"]),
    }


def validate_grpo_initializer(plan: Mapping[str, Any], m2prime_receipt: Mapping[str, Any]) -> dict[str, Any]:
    if m2prime_receipt.get("schema") != M2PRIME_RECEIPT or m2prime_receipt.get("status") != "TASK98_M2_PRIME_PROVENANCE_VERIFIED":
        raise ValueError("Task98 GRPO requires a verified Task98 M2' receipt")
    initializer = plan.get("initializer")
    if not isinstance(initializer, Mapping):
        raise ValueError("Task98 GRPO plan lacks an explicit initializer")
    receipt_sha = canonical_sha(dict(m2prime_receipt))
    expected = {
        "model_role": "TASK98_M2_PRIME",
        "model_root": m2prime_receipt.get("m2prime_model_root"),
        "model_tree_sha256": m2prime_receipt.get("m2prime_tree_sha256"),
        "model_config_sha256": m2prime_receipt.get("m2prime_config_sha256"),
        "m2prime_receipt_sha256": receipt_sha,
        "task98_sft_config_sha256": m2prime_receipt.get("task98_sft_config_sha256"),
    }
    for key, value in expected.items():
        if initializer.get(key) != value:
            raise ValueError(f"Task98 GRPO initializer binding mismatch: {key}")
    if initializer.get("model_tree_sha256") in {M0_TREE_SHA256}:
        raise ValueError("Task98 GRPO may not silently fall back to M0")
    verified_tree = verify_m2prime_artifact(
        Path(str(initializer["model_root"])),
        expected_tree_sha256=str(initializer["model_tree_sha256"]),
        expected_config_sha256=str(initializer["model_config_sha256"]),
    )
    if verified_tree["tree_sha256"] != m2prime_receipt.get("m2prime_tree_sha256"):
        raise ValueError("Task98 GRPO on-disk initializer tree differs from M2' receipt")
    return dict(initializer)


def validate_grpo_completion_receipt(receipt: Mapping[str, Any]) -> dict[str, Any]:
    """Validate the GRPO predecessor and its exact final artifact without loading it."""
    if receipt.get("status") != "TASK98_GRPO_COMPLETE":
        raise ValueError("Task98 evaluation requires a GRPO_COMPLETE receipt")
    for field, expected in (("applied_global_updates", 5), ("fresh_rollouts", 80)):
        value = receipt.get(field)
        if type(value) is not int or value != expected:
            raise ValueError(f"Task98 GRPO completion receipt has invalid {field}")

    m2prime_receipt = receipt.get("m2prime_receipt")
    initializer_plan = receipt.get("initializer_plan")
    if not isinstance(m2prime_receipt, Mapping) or not isinstance(initializer_plan, Mapping):
        raise ValueError("Task98 GRPO completion receipt lacks its M2' predecessor/initializer")
    if receipt.get("m2prime_receipt_sha256") != canonical_sha(dict(m2prime_receipt)):
        raise ValueError("Task98 GRPO completion receipt has a mismatched M2' receipt digest")
    initializer = validate_grpo_initializer(initializer_plan, m2prime_receipt)

    final_model = receipt.get("final_model_identity")
    if not isinstance(final_model, Mapping):
        raise ValueError("Task98 GRPO completion receipt lacks final model identity")
    if final_model.get("model_role") != "TASK98_GRPO_FINAL":
        raise ValueError("Task98 GRPO completion receipt has the wrong final model role")
    model_root = Path(str(final_model.get("model_root", "")))
    if not model_root.is_absolute() or model_root.is_symlink() or not model_root.is_dir():
        raise ValueError("Task98 GRPO final model root is missing or indirect")
    if str(model_root.resolve()) != final_model.get("model_root"):
        raise ValueError("Task98 GRPO final model root is not canonical")
    tree_sha = _sha(final_model, "model_tree_sha256")
    config_sha = _sha(final_model, "model_config_sha256")
    receipt_sha = _sha(final_model, "model_receipt_sha256")
    if config_sha != M0_CONFIG_SHA256:
        raise ValueError("Task98 GRPO final model config differs from frozen Qwen3-8B")
    actual_tree = artifact_tree_identity(model_root)
    if actual_tree["tree_sha256"] != tree_sha:
        raise ValueError("Task98 GRPO final model tree differs from its completion receipt")
    config_file = model_root / "config.json"
    if config_file.is_symlink() or not config_file.is_file() or sha256_file(config_file) != config_sha:
        raise ValueError("Task98 GRPO final model config differs from its completion receipt")
    return {
        "initializer": initializer,
        "m2prime_receipt": dict(m2prime_receipt),
        "m2prime_receipt_sha256": canonical_sha(dict(m2prime_receipt)),
        "final_model_identity": dict(final_model),
        "final_model_receipt_sha256": receipt_sha,
    }


def validate_evaluation_model_binding(*, model_role: str, model_root: str,
                                      model_tree_sha256: str, model_config_sha256: str,
                                      model_receipt_sha256: str,
                                      grpo_identity: Mapping[str, Any],
                                      model_receipt_path: Path | None = None,
                                      model_config_path: Path | None = None) -> None:
    """Bind an evaluation target to a known predecessor/model receipt identity."""
    root = Path(model_root)
    if not root.is_absolute() or str(root.resolve(strict=False)) != model_root:
        raise ValueError("Task98 evaluation model root must be absolute and canonical")
    for field, value in (("model_tree_sha256", model_tree_sha256),
                         ("model_config_sha256", model_config_sha256),
                         ("model_receipt_sha256", model_receipt_sha256)):
        if len(value) != 64 or any(ch not in "0123456789abcdef" for ch in value):
            raise ValueError(f"Task98 evaluation model identity invalid: {field}")
    if model_config_sha256 != M0_CONFIG_SHA256:
        raise ValueError("Task98 evaluation model config differs from frozen Qwen3-8B")

    if model_role == "M0":
        expected = (M0_TREE_SHA256, M0_CONFIG_SHA256, M0_RECEIPT_SHA256)
        if model_receipt_path is None or model_config_path is None:
            raise ValueError("Task98 M0 evaluation requires its real receipt and config paths")
        receipt_path = Path(model_receipt_path)
        config_path = Path(model_config_path)
        for label, path in (("receipt", receipt_path), ("config", config_path)):
            if (not path.is_absolute() or path.is_symlink() or not path.is_file()
                    or str(path.resolve()) != str(path)):
                raise ValueError(f"Task98 M0 {label} path must be an absolute canonical regular file")
        actual_m0 = verify_m0_tree(root, receipt_path, config_path)
        receipt = json.loads(receipt_path.read_text(encoding="utf-8"))
        if receipt.get("final_path") != str(root.resolve()):
            raise ValueError("Task98 M0 receipt final path differs from the evaluated model root")
        if model_root != str(root.resolve()):
            raise ValueError("Task98 M0 evaluation root differs from the verified frozen M0 root")
        if (actual_m0["model_tree_sha256"], actual_m0["config_sha256"],
                actual_m0["receipt_sha256"]) != expected:
            raise ValueError("Task98 M0 on-disk files differ from the frozen model identity")
    elif model_role == "TASK98_M2_PRIME":
        if model_receipt_path is not None or model_config_path is not None:
            raise ValueError("Task98 M2' identity uses its verified GRPO predecessor receipt, not M0 paths")
        initializer = grpo_identity["initializer"]
        expected = (
            str(initializer["model_tree_sha256"]),
            str(initializer["model_config_sha256"]),
            str(initializer["m2prime_receipt_sha256"]),
        )
        if model_root != str(Path(str(initializer["model_root"])).resolve()):
            raise ValueError("Task98 evaluation M2' root differs from the GRPO initializer")
    elif model_role == "TASK98_GRPO_FINAL":
        if model_receipt_path is not None or model_config_path is not None:
            raise ValueError("Task98 GRPO final identity uses its completion receipt, not M0 paths")
        final_model = grpo_identity["final_model_identity"]
        expected = (
            str(final_model["model_tree_sha256"]),
            str(final_model["model_config_sha256"]),
            str(final_model["model_receipt_sha256"]),
        )
        if model_root != final_model["model_root"]:
            raise ValueError("Task98 evaluation final model root differs from GRPO completion")
    else:
        raise ValueError("Task98 evaluation model role is not authorized")
    actual = (model_tree_sha256, model_config_sha256, model_receipt_sha256)
    if actual != expected:
        raise ValueError("Task98 evaluation model identity differs from its bound receipt")


def build_claim_payload(binding: Mapping[str, Any], *, claim_id: str) -> bytes:
    if not claim_id or not isinstance(binding, Mapping):
        raise ValueError("Task98 future claim requires an ID and immutable binding")
    payload = {
        "schema": "TASK98_SFT_GRPO_ATOMIC_CLAIM_V1",
        "claim_id": claim_id,
        "binding": dict(binding),
        "one_shot": {"no_retry_or_resume": True, "stages": ["SFT", "M2_PRIME_MERGE", "GRPO"]},
        "created_by": "Task98 orchestrator after all preflight gates",
    }
    return canonical_bytes(payload)


def create_claim_once(path: Path, payload: bytes, authorization: Mapping[str, Any]) -> str:
    """Future-only claim writer. Not called by any Task98-R command or test."""
    if authorization.get("status") != TASK98_TRAIN_AUTH or authorization.get("training_enabled") is not True:
        raise PermissionError("fresh Task98 training authorization is required before claim creation")
    target = Path(path)
    target.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
    fd = os.open(target, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
    try:
        offset = 0
        while offset < len(payload):
            offset += os.write(fd, payload[offset:])
        os.fsync(fd)
    finally:
        os.close(fd)
    dir_fd = os.open(target.parent, os.O_RDONLY)
    try:
        os.fsync(dir_fd)
    finally:
        os.close(dir_fd)
    return hashlib.sha256(payload).hexdigest()
