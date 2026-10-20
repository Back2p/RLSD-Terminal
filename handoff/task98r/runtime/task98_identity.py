"""Task98 frozen input, M0 and resolved SFT configuration contracts."""
from __future__ import annotations

import hashlib
import json
from pathlib import Path
from typing import Any

from task98_sft_batch import DATASET_SHA256, MANIFEST_SHA256, validate_frozen_dataset

M0_TREE_SHA256 = "54d03d8193142a59c7ca05cc15cf504d64bd64d52583ebb340871bb4675e43db"
M0_RECEIPT_SHA256 = "14760d3e9f004b15f13bd44b1b153ea2652d0df796ba5b288cd9c22a7d601402"
M0_CONFIG_SHA256 = "f7c4eadfbbf522470667b797a3c89be2524832d2d599797248dc304fff447c30"
TASK86_SFT_CONFIG_SHA256 = "e61655bab27d965cccdcf5d598c74008279948c711a782b5db72d5b748bc194b"
TASK86_SFT_RUNNER_SHA256 = "79abc7aac96c6b5b8786b2c36753abe729c8d5878c4132c1b00c4b09d37cd307"
EXPECTED_EXAMPLES = 265
EXPECTED_ROLLOUTS = 48
EXPECTED_ACTION_TOKENS = 26654
EXPECTED_TASKS = 10
WORLD_SIZE = 8

SFT_SCIENCE_FIELDS = {
    "epochs": 1,
    "world_size": 8,
    "per_device_batch_size": 1,
    "gradient_accumulation_steps": 1,
    "optimizer": "adamw_torch",
    "learning_rate": 5e-5,
    "lr_scheduler_type": "constant",
    "warmup_steps": 0,
    "weight_decay": 0.0,
    "max_grad_norm": 1.0,
    "precision": "bf16",
    "gradient_checkpointing": False,
}


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with Path(path).open("rb") as stream:
        for block in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest()


def canonical_sha(value: Any) -> str:
    raw = json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=False).encode()
    return hashlib.sha256(raw).hexdigest()


def verify_m0_tree(model_root: Path, receipt_path: Path, model_config_path: Path) -> dict[str, Any]:
    root = Path(model_root)
    receipt_file = Path(receipt_path)
    config_file = Path(model_config_path)
    if root.is_symlink() or not root.is_dir():
        raise ValueError("Task98 M0 root missing or is a symlink")
    if sha256_file(receipt_file) != M0_RECEIPT_SHA256:
        raise ValueError("Task98 M0 receipt hash mismatch")
    receipt = json.loads(receipt_file.read_text(encoding="utf-8"))
    if receipt.get("status") != "RECOVERED_BY_POSTEXPORT_VALIDATION":
        raise ValueError("Task98 M0 receipt is not a validated model export")
    if receipt.get("final_tree_inventory_sha256") != M0_TREE_SHA256:
        raise ValueError("Task98 M0 tree identity mismatch")
    expected = {
        row["path"]: (int(row["size_bytes"]), row["sha256"])
        for row in receipt.get("final_files", [])
    }
    if len(expected) != 14:
        raise ValueError("Task98 M0 receipt must enumerate exactly 14 files")
    actual: set[str] = set()
    for path in root.rglob("*"):
        if path.is_symlink():
            raise ValueError("Task98 M0 contains an unexpected symlink")
        if path.is_file():
            actual.add(path.relative_to(root).as_posix())
    if actual != set(expected):
        raise ValueError("Task98 M0 file set differs from the frozen receipt")
    total_bytes = 0
    for relative, (expected_size, expected_hash) in expected.items():
        path = root / relative
        if path.stat().st_size != expected_size or sha256_file(path) != expected_hash:
            raise ValueError(f"Task98 M0 receipt mismatch for {relative}")
        total_bytes += expected_size
    if config_file.resolve() != (root / "config.json").resolve():
        raise ValueError("Task98 M0 config path is not the config.json inside the frozen M0 tree")
    config_hash = sha256_file(config_file)
    if config_hash != M0_CONFIG_SHA256:
        raise ValueError("Task98 M0 config.json hash mismatch")
    return {
        "model_tree_sha256": M0_TREE_SHA256,
        "receipt_sha256": M0_RECEIPT_SHA256,
        "config_sha256": config_hash,
        "file_count": len(expected),
        "bytes": total_bytes,
    }


def validate_task98_sft_config(path: Path) -> dict[str, Any]:
    config_path = Path(path)
    config_hash = sha256_file(config_path)
    config = json.loads(config_path.read_text(encoding="utf-8"))
    if config.get("schema") != "task98_expanded_sft_config_v1":
        raise ValueError("Task98 SFT config schema mismatch")
    if config.get("parent_config_sha256") != TASK86_SFT_CONFIG_SHA256:
        raise ValueError("Task98 SFT config is not derived from the frozen Task86 config")
    for key, expected in SFT_SCIENCE_FIELDS.items():
        if config.get(key) != expected:
            raise ValueError(f"Task98 SFT scientific field changed: {key}")
    expected_data = {
        "base_model_tree_sha256": M0_TREE_SHA256,
        "base_model_receipt_sha256": M0_RECEIPT_SHA256,
        "base_model_config_sha256": M0_CONFIG_SHA256,
        "data_sha256": DATASET_SHA256,
        "data_manifest_sha256": MANIFEST_SHA256,
        "train_examples": EXPECTED_EXAMPLES,
        "unique_successful_rollouts": EXPECTED_ROLLOUTS,
        "train_task_count": EXPECTED_TASKS,
        "action_tokens": EXPECTED_ACTION_TOKENS,
        "zero_weight_padding_rows": 7,
        "optimizer_updates": "derive_from_actual_Trainer_dataloader_and_resolved_gradient_accumulation",
    }
    for key, expected in expected_data.items():
        if config.get(key) != expected:
            raise ValueError(f"Task98 SFT data-derived contract mismatch: {key}")
    expected_runtime_science = {
        "optimizer": "adamw_torch",
        "loss_reduction": "global mean of per-example mean action-token cross-entropy; zero-weight padding excluded",
        "save_strategy": "no intermediate checkpoint; final adapter only",
        "resume": False,
        "fsdp": {
            "strategy": "full_shard auto_wrap",
            "transformer_layer_cls_to_wrap": ["Qwen3DecoderLayer"],
            "use_orig_params": True,
            "activation_checkpointing": True,
        },
    }
    for key, expected in expected_runtime_science.items():
        if config.get(key) != expected:
            raise ValueError(f"Task98 frozen runtime/science contract mismatch: {key}")
    lora = config.get("lora") or {}
    if lora != {
        "r": 8, "alpha": 16, "dropout": 0.0,
        "target_modules": ["q_proj", "k_proj", "v_proj", "o_proj"], "bias": "none",
    }:
        raise ValueError("Task98 SFT LoRA configuration differs from Task86")
    return {"config_sha256": config_hash, "config": config}


def validate_task98_frozen_data(dataset_path: Path, manifest_path: Path) -> tuple[list[dict[str, Any]], dict[str, Any]]:
    rows, identity = validate_frozen_dataset(dataset_path, manifest_path)
    if ((identity["examples"], identity["unique_rollouts"], identity["action_tokens"])
            != (EXPECTED_EXAMPLES, EXPECTED_ROLLOUTS, EXPECTED_ACTION_TOKENS)):
        raise ValueError("Task98 frozen data identity summary mismatch")
    return rows, identity
