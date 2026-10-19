#!/usr/bin/env python3
"""Task98 model-free preflight entrypoint; deliberately has no train mode."""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path
from typing import Any

HERE = Path(__file__).resolve().parent
HANDOFF = HERE.parents[1]
TASK98_RUNTIME = HANDOFF / "task98" / "runtime"
if str(TASK98_RUNTIME) not in sys.path:
    sys.path.insert(0, str(TASK98_RUNTIME))

from task98_runner import Task98ProductionRunner
from task98_sft_runtime import build_task98_training_dataset
from task98_identity import (
    TASK86_SFT_CONFIG_SHA256, validate_task98_frozen_data,
    validate_task98_sft_config, verify_m0_tree,
)


def preflight(*, dataset: Path, manifest: Path, m0: Path, m0_receipt: Path,
              m0_config: Path, sft_parent_config: Path, sft_config: Path,
              authorization_namespace: str, claim_path: Path,
              output_root: Path) -> dict[str, Any]:
    if not authorization_namespace.startswith("TASK98_"):
        raise ValueError("Task98 authorization namespace must be task-specific")
    for label, path in (("dataset", dataset), ("manifest", manifest),
                        ("M0", m0), ("M0 receipt", m0_receipt),
                        ("M0 config", m0_config), ("SFT parent config", sft_parent_config),
                        ("Task98 config", sft_config)):
        if Path(path).is_symlink():
            raise ValueError(f"Task98 {label} path must not be a symlink")
    rows, data_identity = validate_task98_frozen_data(dataset, manifest)
    model_identity = verify_m0_tree(m0, m0_receipt, m0_config)
    if sft_parent_config.is_symlink() or not sft_parent_config.is_file():
        raise ValueError("Task86 parent SFT config is missing or indirect")
    from task98_identity import sha256_file
    parent_config_sha = sha256_file(sft_parent_config)
    if parent_config_sha != TASK86_SFT_CONFIG_SHA256:
        raise ValueError("Task98 parent SFT science config differs from frozen Task86")
    sft_config_record = validate_task98_sft_config(sft_config)
    training_dataset, loader_identity = build_task98_training_dataset(rows, world_size=8)
    if loader_identity["real_examples"] != data_identity["examples"]:
        raise RuntimeError("Task98 loader does not preserve all certified positive rows")
    if loader_identity["padding_rows"] != 7 or loader_identity["dataset_rows"] != 272:
        raise RuntimeError("Task98 distributed data path did not create the frozen 7-row zero-weight pad")
    if loader_identity["action_tokens"] != data_identity["action_tokens"]:
        raise RuntimeError("Task98 loader dropped or altered an Action target span")
    if output_root.exists() or output_root.is_symlink():
        raise FileExistsError("Task98 run root already exists; refuse reuse/overwrite")
    if claim_path.exists() or claim_path.is_symlink():
        raise FileExistsError("Task98 one-shot claim already exists; refuse resume/retry")

    bindings = {
        "dataset_sha256": data_identity["dataset_sha256"],
        "data_manifest_sha256": data_identity["manifest_sha256"],
        "m0_tree_sha256": model_identity["model_tree_sha256"],
        "m0_receipt_sha256": model_identity["receipt_sha256"],
        "m0_config_sha256": model_identity["config_sha256"],
        "task86_parent_sft_config_sha256": parent_config_sha,
        "task98_sft_config_sha256": sft_config_record["config_sha256"],
    }
    runner = Task98ProductionRunner(
        runtime_root=HERE,
        claim_path=claim_path,
        output_root=output_root,
    )
    runner_preview = runner.dry_run(validated_bindings=bindings)
    plan = runner_preview["orchestrator_preview"]
    return {
        "schema": "task98r_sft_production_preflight_v1",
        "status": "TASK98R_SFT_ENTRYPOINT_PREFLIGHT_PASS",
        "data_identity": data_identity,
        "m0_identity": model_identity,
        "parent_sft_config_sha256": parent_config_sha,
        "task98_sft_config_sha256": sft_config_record["config_sha256"],
        "rows_in_frozen_file": len(rows),
        "production_dataset_path": loader_identity,
        "trainer_and_model_initialized": False,
        "future_authorization_namespace": authorization_namespace,
        "future_claim_path": str(claim_path),
        "future_output_root": str(output_root),
        "claim_created": False,
        "output_root_created": False,
        "dispatch_called": False,
        "model_loads": 0,
        "training_forwards": 0,
        "generation": 0,
        "optimizer_updates": 0,
        "merge": 0,
        "evaluation": 0,
        "orchestrator_preview": plan,
        "production_runner_preview": runner_preview,
    }


def write_attestation_exclusive(path: Path, value: dict[str, Any]) -> None:
    import os
    target = Path(path)
    target.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
    payload = (json.dumps(value, sort_keys=True, indent=2) + "\n").encode("utf-8")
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


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--mode", choices=("preflight",), required=True)
    parser.add_argument("--dataset", type=Path, required=True)
    parser.add_argument("--manifest", type=Path, required=True)
    parser.add_argument("--m0", type=Path, required=True)
    parser.add_argument("--m0-receipt", type=Path, required=True)
    parser.add_argument("--m0-config", type=Path, required=True)
    parser.add_argument("--sft-parent-config", type=Path, required=True)
    parser.add_argument("--sft-config", type=Path, required=True)
    parser.add_argument("--authorization-namespace", required=True)
    parser.add_argument("--claim-path", type=Path, required=True)
    parser.add_argument("--output-root", type=Path, required=True)
    parser.add_argument("--attestation-output", type=Path)
    args = parser.parse_args()
    result = preflight(
        dataset=args.dataset, manifest=args.manifest, m0=args.m0,
        m0_receipt=args.m0_receipt, m0_config=args.m0_config,
        sft_parent_config=args.sft_parent_config, sft_config=args.sft_config,
        authorization_namespace=args.authorization_namespace,
        claim_path=args.claim_path, output_root=args.output_root,
    )
    if args.attestation_output:
        write_attestation_exclusive(args.attestation_output, result)
    print(json.dumps(result, sort_keys=True, indent=2), flush=True)


if __name__ == "__main__":
    main()
