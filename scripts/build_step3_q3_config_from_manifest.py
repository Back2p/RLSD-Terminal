#!/usr/bin/env python3
"""Bind the Q3 qualification config to the authoritative Step3 export manifest."""

from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path
from typing import Any


EXPECTED_MANIFEST_SHA256 = "dbae89a29bd27e4ae97bd2e676be1889abe5a0982e7e761baffeb7a6ace7758e"
EXPECTED_SCHEMA = "TASK117_V12_STEP3_HF_EXPORT_V1"


def _read_object(path: Path) -> tuple[dict[str, Any], bytes]:
    raw = path.read_bytes()
    value = json.loads(raw)
    if not isinstance(value, dict):
        raise ValueError(f"expected a JSON object: {path}")
    return value, raw


def build_config(
    template_path: Path,
    manifest_path: Path,
    *,
    run_id: str | None = None,
    run_root: str | None = None,
    branch: str | None = None,
    authorization_comment_id: int | None = None,
    authorization_url: str | None = None,
) -> dict[str, Any]:
    config, _ = _read_object(template_path)
    manifest, raw_manifest = _read_object(manifest_path)
    observed_manifest_sha = hashlib.sha256(raw_manifest).hexdigest()
    if observed_manifest_sha != EXPECTED_MANIFEST_SHA256:
        raise ValueError(
            "authoritative export manifest SHA mismatch: "
            f"{observed_manifest_sha} != {EXPECTED_MANIFEST_SHA256}"
        )
    if (
        manifest.get("schema") != EXPECTED_SCHEMA
        or manifest.get("global_step") != 3
        or manifest.get("tensor_count") != 399
        or manifest.get("tensor_dtype") != "float32"
        or manifest.get("model_type") != "qwen3"
        or manifest.get("architecture") != ["Qwen3ForCausalLM"]
        or manifest.get("init_identity_status") != "INIT_IDENTITY_UNPROVEN"
    ):
        raise ValueError("export manifest metadata does not match the frozen Step3 artifact")
    metadata = manifest.get("metadata_file_sha256")
    if not isinstance(metadata, dict) or not metadata:
        raise ValueError("export manifest has no metadata_file_sha256 object")
    if any(
        not isinstance(name, str)
        or not isinstance(digest, str)
        or len(digest) != 64
        or any(char not in "0123456789abcdef" for char in digest)
        for name, digest in metadata.items()
    ):
        raise ValueError("export manifest metadata map contains an invalid SHA256")

    model = config["model"]
    if model.get("path") != "/mnt/data/ywj/task117_v12_step3_export_20261025/export/global_step_3":
        raise ValueError("template model path differs from the frozen Step3 export")
    model["export_manifest_file"] = "step3_export_manifest.json"
    model["export_manifest_sha256"] = observed_manifest_sha
    model["weights_file"] = manifest["weights_file"]
    model["weights_sha256"] = manifest["weights_sha256"]
    model["metadata_file_sha256"] = dict(metadata)
    model["init_identity_status"] = manifest["init_identity_status"]
    model["global_step"] = manifest["global_step"]
    identity_values = (run_id, run_root, branch, authorization_comment_id, authorization_url)
    if any(value is not None for value in identity_values):
        if any(value is None for value in identity_values):
            raise ValueError("independent run identity requires all five identity fields")
        config["run_id"] = run_id
        config["run_root"] = run_root
        config["claim_path"] = f"{run_root}/status/GPU_RUNTIME_QUAL_CLAIM.json"
        config["authorization"]["issue_comment_id"] = authorization_comment_id
        config["authorization"]["issue_url"] = authorization_url
        config["execution"]["branch"] = branch
    return config


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--template", type=Path, required=True)
    parser.add_argument("--manifest", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--run-id")
    parser.add_argument("--run-root")
    parser.add_argument("--branch")
    parser.add_argument("--authorization-comment-id", type=int)
    parser.add_argument("--authorization-url")
    args = parser.parse_args()
    config = build_config(
        args.template,
        args.manifest,
        run_id=args.run_id,
        run_root=args.run_root,
        branch=args.branch,
        authorization_comment_id=args.authorization_comment_id,
        authorization_url=args.authorization_url,
    )
    args.output.write_text(
        json.dumps(config, indent=2, sort_keys=False, ensure_ascii=False) + "\n",
        encoding="utf-8",
    )
    print(json.dumps({
        "status": "CONFIG_BOUND_TO_VERIFIED_EXPORT_MANIFEST",
        "manifest_path": str(args.manifest),
        "manifest_sha256": EXPECTED_MANIFEST_SHA256,
        "metadata_names": sorted(config["model"]["metadata_file_sha256"]),
        "output_path": str(args.output),
        "output_sha256": hashlib.sha256(args.output.read_bytes()).hexdigest(),
    }, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
