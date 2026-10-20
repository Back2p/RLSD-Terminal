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
from task98_sft_executor import (
    SFTPaths, public_preflight_record, validate_sft_inputs,
)


def preflight(*, dataset: Path, manifest: Path, m0: Path, m0_receipt: Path,
              m0_config: Path, sft_parent_config: Path, sft_config: Path,
              authorization_namespace: str, claim_path: Path,
              output_root: Path, sft_stage_config: Path | None = None,
              merge_stage_config: Path | None = None) -> dict[str, Any]:
    if not authorization_namespace.startswith("TASK98_"):
        raise ValueError("Task98 authorization namespace must be task-specific")
    paths = SFTPaths(
        dataset=dataset, manifest=manifest, m0_root=m0,
        m0_receipt=m0_receipt, m0_config=m0_config,
        task86_parent_config=sft_parent_config, task98_sft_config=sft_config,
        claim_path=claim_path, run_root=output_root,
        **({"sft_stage_config": sft_stage_config} if sft_stage_config else {}),
        **({"merge_stage_config": merge_stage_config} if merge_stage_config else {}),
    )
    sft_record = validate_sft_inputs(
        paths, require_claim_absent=True, require_run_root_absent=True)
    bindings = dict(sft_record["bindings"])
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
        "data_identity": sft_record["data_identity"],
        "m0_identity": sft_record["m0_identity"],
        "parent_sft_config_sha256": sft_record["task86_parent_sft_config_sha256"],
        "task98_sft_config_sha256": sft_record["task98_sft_config_sha256"],
        "stage_config_sha256": sft_record["stage_config_sha256"],
        "rows_in_frozen_file": sft_record["data_identity"]["examples"],
        "production_dataset_path": sft_record["dataset_loader_identity"],
        "sft_execution_preflight": public_preflight_record(sft_record),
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
    parser.add_argument("--sft-stage-config", type=Path)
    parser.add_argument("--merge-stage-config", type=Path)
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
        sft_stage_config=args.sft_stage_config,
        merge_stage_config=args.merge_stage_config,
    )
    if args.attestation_output:
        write_attestation_exclusive(args.attestation_output, result)
    print(json.dumps(result, sort_keys=True, indent=2), flush=True)


if __name__ == "__main__":
    main()
