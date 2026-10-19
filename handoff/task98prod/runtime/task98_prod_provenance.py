"""Task98-PROD final-export provenance, including the frozen FSDP config form.

The SFT/merge provenance remains in the reviewed Task98-R module.  The final
GRPO export is different: the proven Task86 Trainer writes the known FSDP
architecture metadata.  This module validates that exact export contract
without changing the frozen training recipe or historical Task98-R code.
"""
from __future__ import annotations

import hashlib
import json
from pathlib import Path
from typing import Any, Mapping

from task98_provenance import (
    artifact_tree_identity,
    canonical_sha,
    validate_grpo_initializer,
)
from task98_merge_executor import verify_seven_shard_index


EXPECTED_FSDP_EXPORT_CONFIG_SHA256 = "a0d9d1b1b79e5632791e524a1b0e0cab0f7c3e328feb598e02c1b112658350a8"
EXPECTED_FSDP_ARCHITECTURES = ["FSDPQwen3ForCausalLM"]


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with Path(path).open("rb") as stream:
        for block in iter(lambda: stream.read(4 * 1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest()


def _require_sha(value: Any, field: str) -> str:
    result = str(value or "")
    if len(result) != 64 or any(char not in "0123456789abcdef" for char in result):
        raise ValueError(f"Task98 invalid SHA256: {field}")
    return result


def validate_grpo_completion_receipt(receipt: Mapping[str, Any]) -> dict[str, Any]:
    """Check the canonical GRPO ledger and its immutable final export receipt."""
    if receipt.get("status") != "TASK98_GRPO_COMPLETE":
        raise ValueError("Task98 evaluation requires a complete GRPO receipt")
    if type(receipt.get("applied_global_updates")) is not int or receipt["applied_global_updates"] != 5:
        raise ValueError("Task98 GRPO receipt must prove exactly five applied global updates")
    if type(receipt.get("fresh_rollouts")) is not int or receipt["fresh_rollouts"] != 80:
        raise ValueError("Task98 GRPO receipt must prove exactly 80 fresh rollouts")
    if receipt.get("train_dev_disjoint") is not True:
        raise ValueError("Task98 GRPO receipt lacks frozen TRAIN10/DEV10 disjointness")
    claim_sha = _require_sha(receipt.get("training_claim_sha256"), "training_claim_sha256")

    m2_receipt = receipt.get("m2prime_receipt")
    plan = receipt.get("initializer_plan")
    if not isinstance(m2_receipt, Mapping) or not isinstance(plan, Mapping):
        raise ValueError("Task98 GRPO receipt lacks its M2-prime predecessor and initializer plan")
    m2_sha = canonical_sha(dict(m2_receipt))
    if receipt.get("m2prime_receipt_sha256") != m2_sha:
        raise ValueError("Task98 GRPO receipt has a mismatched M2-prime receipt digest")
    initializer = validate_grpo_initializer(plan, m2_receipt)

    final = receipt.get("final_model_identity")
    if not isinstance(final, Mapping) or final.get("model_role") != "TASK98_GRPO_FINAL":
        raise ValueError("Task98 GRPO receipt has no final model identity")
    root = Path(str(final.get("model_root", "")))
    if not root.is_absolute() or root.is_symlink() or not root.is_dir():
        raise ValueError("Task98 GRPO final model root is absent or indirect")
    root = root.resolve(strict=True)
    if str(root) != final.get("model_root"):
        raise ValueError("Task98 GRPO final model root is not canonical")
    attempt_root = root.parents[3] if len(root.parents) > 3 else None
    if (attempt_root is None or attempt_root.name not in {f"attempt-{i:02d}" for i in range(1, 4)}
            or root.parent.parent.name != "grpo_final" or root.parent.name != "global_step_6"):
        raise ValueError("Task98 final model is outside the fresh attempt-NN/global_step_6 export namespace")

    tree_sha = _require_sha(final.get("model_tree_sha256"), "final_model_identity.model_tree_sha256")
    config_sha = _require_sha(final.get("model_config_sha256"), "final_model_identity.model_config_sha256")
    if config_sha != EXPECTED_FSDP_EXPORT_CONFIG_SHA256:
        raise ValueError("Task98 final config is not the byte-pinned Task86 FSDP export config")
    identity = artifact_tree_identity(root)
    if identity["tree_sha256"] != tree_sha:
        raise ValueError("Task98 final model tree changed after its GRPO receipt")
    config_path = root / "config.json"
    if config_path.is_symlink() or not config_path.is_file() or sha256_file(config_path) != config_sha:
        raise ValueError("Task98 final model config identity mismatch")
    config = json.loads(config_path.read_text(encoding="utf-8"))
    if config.get("model_type") != "qwen3" or config.get("architectures") != EXPECTED_FSDP_ARCHITECTURES:
        raise ValueError("Task98 final export config does not declare the frozen Qwen3 FSDP architecture")
    shards = verify_seven_shard_index(root)

    export_receipt_path = Path(str(final.get("model_receipt_path", "")))
    export_receipt_sha = _require_sha(final.get("model_receipt_sha256"), "final_model_identity.model_receipt_sha256")
    if (not export_receipt_path.is_absolute() or export_receipt_path.is_symlink()
            or not export_receipt_path.is_file() or sha256_file(export_receipt_path) != export_receipt_sha):
        raise ValueError("Task98 final export attestation is absent or changed")
    export_receipt = json.loads(export_receipt_path.read_text(encoding="utf-8"))
    if (export_receipt.get("status") != "TASK98_FINAL_EXPORT_VALIDATED"
            or export_receipt.get("model_root") != str(root)
            or export_receipt.get("model_tree_sha256") != tree_sha
            or export_receipt.get("model_config_sha256") != config_sha
            or export_receipt.get("training_claim_sha256") != claim_sha):
        raise ValueError("Task98 final export attestation does not bind the exact model and claim")
    if int(export_receipt.get("changed_tensor_count_vs_m2prime", 0)) <= 0:
        raise ValueError("Task98 final export attestation does not prove nonzero parameter change")

    return {
        "initializer": initializer,
        "m2prime_receipt": dict(m2_receipt),
        "m2prime_receipt_sha256": m2_sha,
        "final_model_identity": dict(final),
        "final_model_receipt_sha256": export_receipt_sha,
        "final_model_tree_identity": identity,
        "seven_shard_index": shards,
    }


def validate_evaluation_model_binding(*, model_role: str, model_root: str,
                                      model_tree_sha256: str, model_config_sha256: str,
                                      model_receipt_sha256: str,
                                      grpo_identity: Mapping[str, Any]) -> None:
    """Require the evaluator target to be the already-validated GRPO export."""
    final = grpo_identity.get("final_model_identity")
    if not isinstance(final, Mapping):
        raise ValueError("Task98 evaluation has no validated GRPO final model")
    supplied = (model_role, model_root, model_tree_sha256, model_config_sha256, model_receipt_sha256)
    expected = (final.get("model_role"), final.get("model_root"), final.get("model_tree_sha256"),
                final.get("model_config_sha256"), final.get("model_receipt_sha256"))
    if supplied != expected:
        raise ValueError("Task98 evaluation model binding differs from its GRPO predecessor receipt")
