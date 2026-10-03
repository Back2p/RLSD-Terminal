#!/usr/bin/env python3
"""Seal Protocol187's execution overlay without rewriting frozen R3 data.

The original training manifest, selected19 JSONL, model inventory, and paired
endpoint manifest remain byte-for-byte immutable. This sidecar binds the
selective-logits trainer/runtime overlay to those inputs.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
from pathlib import Path
import subprocess
from typing import Any


ROOT = Path(__file__).resolve().parents[1]
EVIDENCE = ROOT / "docs/evidence/r3_text_reconstructed_20261002"
SOURCE_MANIFEST = EVIDENCE / "training_data/data/training_manifest.json"
SOURCE_JSONL = EVIDENCE / "training_data/data/selected19_sft.jsonl"
MODEL_INVENTORY = EVIDENCE / "manifests/qwen3_8b_model_inventory.json"
ENDPOINT_MANIFEST = EVIDENCE / "manifests/paired_n20_endpoint_manifest.json"
BASE_ENDPOINT_ROOT = EVIDENCE / "base_endpoint/endpoint_base_seed17_eval40"
BASE_ENDPOINT_EVIDENCE = {
    "summary": EVIDENCE / "base_endpoint/summary.json",
    "seal": BASE_ENDPOINT_ROOT / "R3_ENDPOINT_SEAL.json",
    "trajectories": BASE_ENDPOINT_ROOT / "trajectories.jsonl",
    "assistant_outputs": BASE_ENDPOINT_ROOT / "assistant_outputs.jsonl",
}
RUNTIME_SOURCES = {
    "materializer": ROOT / "scripts/r3_materialize_sft_data.py",
    "selective_logits": ROOT / "scripts/r3_sft_selective_logits.py",
    "trainer": ROOT / "scripts/r3_train_sft.py",
    "serializer": ROOT / "src/terminal_rlsd/r3_sft.py",
    "provenance_validator": ROOT / "src/terminal_rlsd/provenance.py",
}
BASE_SOURCES = {
    "materializer": "scripts/r3_materialize_sft_data.py",
    "provenance_validator": "src/terminal_rlsd/provenance.py",
    "serializer": "src/terminal_rlsd/r3_sft.py",
    "trainer": "scripts/r3_train_sft.py",
}
EXPECTED_ORIGINAL_MANIFEST_SHA256 = "e3bd0a7db32c46d2454a76b2db9ac5c632efc18edaae4e63e03f52934d3b4336"
EXPECTED_JSONL_SHA256 = "ad0f284b5ec5c6a72d49c492a589af3a594bc807701cee81e330f6cc6f707507"
EXPECTED_MODEL_INVENTORY_SHA256 = "3e1214d1d8bf3ca631dafe2b04462720e8003d463fff82fda0dccb110816ff4d"
EXPECTED_ENDPOINT_MANIFEST_SHA256 = "4493012d807081dfb1bcce7d7a8a714634a22739487dcbf0cd37a45a630840d4"
EXPECTED_BASE_ENDPOINT_EVIDENCE_SHA256 = {
    "summary": "e82c11cab3d32e950a4b6b04842764c0c221120c3b483b81dd5b5b865cddefb3",
    "seal": "28032839a7fa23d411fa4922cf6513248e0a0b4bdbb69c2efe2a4506a3042c1d",
    "trajectories": "e81bab8576f086e6e4923d3c86c70a7c2248e03beb621a0daa05fde30c7cb619",
    "assistant_outputs": "a86a6b996ff593ba99322cc671aa986fd1a6f4021c532793b0555c58bdaeb50c",
}
EXPECTED_ORIGINAL_SOURCE_BINDING = {
    "materializer": "2c9a969c01c5cbf739b8a6ebc5f4a5778aaf97c34b6b0fae439fe5c0648cebda",
    "provenance_validator": "a32178d60bf3584aa37370b9548102fba68b2268cba04e45d1e14a6c53017f9b",
    "serializer": "b3132966306b7c40df8b04bb6c0c9460e08931e0e6011c223090f75be49bd329",
    "trainer": "3c7fcbd343c9d0f47eb624009e2e0d93c4e3bc3205dae334053336bf24cc765f",
}
EXPECTED_BASE_COMMIT = "35cd6df836a0ded088a5f9dc01c8762868f8e60a"


def sha256_bytes(value: bytes) -> str:
    return hashlib.sha256(value).hexdigest()


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with Path(path).open("rb") as handle:
        for chunk in iter(lambda: handle.read(4 * 1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def require_regular_file(path: Path, label: str) -> None:
    if path.is_symlink() or not path.is_file():
        raise RuntimeError(f"{label} must be a regular non-symlink file: {path}")


def canonical_sha(value: Any) -> str:
    raw = json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=False).encode()
    return sha256_bytes(raw)


def write_new_json(path: Path, payload: dict[str, Any]) -> None:
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    raw = (json.dumps(payload, sort_keys=True, indent=2, ensure_ascii=False) + "\n").encode()
    fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o644)
    with os.fdopen(fd, "wb") as handle:
        handle.write(raw)
        handle.flush()
        os.fsync(handle.fileno())
    dir_fd = os.open(path.parent, os.O_RDONLY)
    try:
        os.fsync(dir_fd)
    finally:
        os.close(dir_fd)


def git_blob_sha(commit: str, relative_path: str) -> str:
    result = subprocess.run(
        ["git", "show", f"{commit}:{relative_path}"],
        cwd=ROOT,
        check=True,
        capture_output=True,
    )
    return sha256_bytes(result.stdout)


def build_binding() -> dict[str, Any]:
    for path, label in (
        (SOURCE_MANIFEST, "frozen original training manifest"),
        (SOURCE_JSONL, "frozen selected19 training JSONL"),
        (MODEL_INVENTORY, "frozen Qwen3-8B model inventory"),
        (ENDPOINT_MANIFEST, "frozen paired endpoint manifest"),
        *[(path, f"frozen BASE endpoint {name}") for name, path in BASE_ENDPOINT_EVIDENCE.items()],
        *[(path, f"runtime source {name}") for name, path in RUNTIME_SOURCES.items()],
    ):
        require_regular_file(path, label)
    if sha256_file(SOURCE_MANIFEST) != EXPECTED_ORIGINAL_MANIFEST_SHA256:
        raise RuntimeError("immutable original R3 training manifest hash mismatch")
    if sha256_file(SOURCE_JSONL) != EXPECTED_JSONL_SHA256:
        raise RuntimeError("immutable selected19 JSONL hash mismatch")
    if sha256_file(MODEL_INVENTORY) != EXPECTED_MODEL_INVENTORY_SHA256:
        raise RuntimeError("immutable Qwen3-8B model inventory hash mismatch")
    if sha256_file(ENDPOINT_MANIFEST) != EXPECTED_ENDPOINT_MANIFEST_SHA256:
        raise RuntimeError("immutable paired endpoint manifest hash mismatch")
    base_endpoint_hashes = {
        name: sha256_file(path) for name, path in BASE_ENDPOINT_EVIDENCE.items()
    }
    if base_endpoint_hashes != EXPECTED_BASE_ENDPOINT_EVIDENCE_SHA256:
        raise RuntimeError("immutable paired BASE endpoint evidence hash mismatch")
    original = json.loads(SOURCE_MANIFEST.read_text(encoding="utf-8"))
    if original.get("status") != "R3_SELECTED19_TRAINING_DATA_FROZEN":
        raise RuntimeError("original R3 training data manifest is not the frozen selected19 manifest")
    if original.get("execution_source_sha256") != EXPECTED_ORIGINAL_SOURCE_BINDING:
        raise RuntimeError("original Protocol186 source binding differs from the sealed contract")
    if original.get("action_label_token_presentations") != 48087:
        raise RuntimeError("frozen action-label exposure differs from the 48,087 presentation contract")
    config = original.get("training_config")
    if canonical_sha(config) != "45c04daf65af7ab236da9d183558f27835a5dc751b4582096f78d51b41fdbbf5":
        raise RuntimeError("frozen training configuration hash changed")
    if original.get("r3_execution_commit") != EXPECTED_BASE_COMMIT:
        raise RuntimeError("original R3 data manifest is not bound to the expected frozen source commit")

    base_hashes = {
        name: git_blob_sha(EXPECTED_BASE_COMMIT, relative_path)
        for name, relative_path in BASE_SOURCES.items()
    }
    if base_hashes != EXPECTED_ORIGINAL_SOURCE_BINDING:
        raise RuntimeError("the frozen Protocol186 source blobs no longer match the original data manifest")
    source_hashes = {name: sha256_file(path) for name, path in RUNTIME_SOURCES.items()}
    if source_hashes["materializer"] != base_hashes["materializer"]:
        raise RuntimeError("R3 materializer changed outside the allowed Protocol187 overlay")
    if source_hashes["serializer"] != base_hashes["serializer"]:
        raise RuntimeError("R3 serializer changed outside the allowed Protocol187 overlay")
    if source_hashes["provenance_validator"] != base_hashes["provenance_validator"]:
        raise RuntimeError("R3 provenance validator changed outside the allowed Protocol187 overlay")

    head = subprocess.run(
        ["git", "rev-parse", f"{EXPECTED_BASE_COMMIT}^{{commit}}"],
        cwd=ROOT,
        check=True,
        capture_output=True,
        text=True,
    ).stdout.strip()
    if head != EXPECTED_BASE_COMMIT:
        raise RuntimeError("frozen R3 source base commit is unavailable or changed")

    return {
        "schema_version": 1,
        "status": "R3_PROTOCOL187_EXECUTION_BINDING_FROZEN",
        "protocol": "Protocol187",
        "original_training_manifest_sha256": sha256_file(SOURCE_MANIFEST),
        "training_jsonl_sha256": sha256_file(SOURCE_JSONL),
        "model_inventory_sha256": sha256_file(MODEL_INVENTORY),
        "endpoint_manifest_sha256": sha256_file(ENDPOINT_MANIFEST),
        "base_endpoint_evidence_sha256": base_endpoint_hashes,
        "r3_execution_commit": head,
        "training_config": config,
        "training_config_canonical_sha256": canonical_sha(config),
        "execution_source_sha256": source_hashes,
        "frozen_base_source_sha256": base_hashes,
        "runtime_overlay": {
            "loss_implementation": "selective Qwen3 logits_to_keep over exactly active positions from labels[1:]",
            "loss_reduction": "sum over the same non-ignored action targets, then unchanged existing global token normalization",
            "compiled_rmsnorm": "unchanged attempt04 fullgraph dynamic compile wrapper",
            "attention_backend": "flash_attention_2 as in attempt04",
            "scientific_configuration_changed": False,
            "training_examples_changed": False,
            "labels_or_action_token_set_changed": False,
            "model_or_tokenizer_changed": False,
            "optimizer_or_schedule_changed": False,
            "endpoint_manifest_changed": False,
        },
        "execution_claim": "new operational source binding only; original R3 training manifest and data bytes remain unchanged",
        "generation_calls": 0,
        "optimizer_updates": 0,
        "endpoint_trajectories": 0,
    }


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    binding = build_binding()
    write_new_json(args.output, binding)
    print(
        json.dumps(
            {
                "status": binding["status"],
                "output": str(args.output),
                "output_sha256": sha256_file(args.output),
                "canonical_sha256": canonical_sha(binding),
                "original_training_manifest_sha256": binding["original_training_manifest_sha256"],
                "training_jsonl_sha256": binding["training_jsonl_sha256"],
                "training_config_canonical_sha256": binding["training_config_canonical_sha256"],
                "execution_source_sha256": binding["execution_source_sha256"],
                "generation_calls": 0,
                "optimizer_updates": 0,
                "endpoint_trajectories": 0,
            },
            sort_keys=True,
        ),
        flush=True,
    )


if __name__ == "__main__":
    main()
