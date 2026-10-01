#!/usr/bin/env python3
"""Protocol174 one-shot, stdlib-only dispatcher for the frozen TASK04 V5 U10 endpoint.

This program has no training/high/retry path. Its only model-bearing command is a single
frozen TASK03 evaluator invocation after the exclusive Protocol174 claim.
"""

from __future__ import annotations

import argparse
import hashlib
import importlib.util
import json
import os
import shutil
import socket
import subprocess
import sys
import time
from pathlib import Path
from typing import Any


TASK04_ROOT = Path("/mnt/data/ywj/formal_v23_weekly_task04_grpo_lr_20260929_build01")
TASK03_ROOT = Path("/mnt/data/ywj/formal_v23_weekly_task03_grpo_length_20260928_build04")
N20_ROOT = Path("/mnt/data/ywj/formal_v23_monday_n36_pilot_20260926/recovery/post_incident_n20_20260927/training/seed17_n20_controlled_20260927")
PINNED_PYTHON = Path("/mnt/data/ywj/rlsd_terminal_runtime08/venv/bin/python")
BUNDLE_ROOT = Path("/mnt/data/ywj/formal_v23_task04_transport170/protocol172_v5_execution_3d9f43c1e18fae2da0caf85088fff5311f92f649")

EVIDENCE_ROOT = Path("docs/evidence/formal_v23_weekly_task04_grpo_lr_20260929_build01")
SOURCE_EXPORT = TASK04_ROOT / "runs/lr_low_recovery169_v5/exports/global_step_10/policy"
COMPAT_ROOT = TASK04_ROOT / "compat/lr_low_recovery169_v5_update10"
COMPAT_POLICY = COMPAT_ROOT / "policy"
ENDPOINT_ROOT = TASK04_ROOT / "runs/lr_low_recovery169_v5_endpoint"
TASK03_EVALUATOR = TASK03_ROOT / "runtime/task03_eval.py"
ENDPOINT_MANIFEST = TASK03_ROOT / "manifests/task03_eval_manifest.json"
TRAIN_PARQUET = N20_ROOT / "data/train20_seed17.parquet"
PROTOCOL172_TRAINING_CLOSEOUT = TASK04_ROOT / "status/task04_v5_fail_closed_endpoint_path_mismatch.json"
OLD_RECOVERY_DIR = TASK04_ROOT / "status/v5_endpoint_recovery"
PROTOCOL173_DOCUMENT_OLD = OLD_RECOVERY_DIR / "Protocol173.md"
PROTOCOL173_FAIL_CLOSED = OLD_RECOVERY_DIR / "task04_v5_u10_endpoint_recovery_fail_closed.json"
PROTOCOL173_INVENTORY = OLD_RECOVERY_DIR / "task04_v5_u10_export_inventory.json"
PROTOCOL173_INVENTORY_DIGEST = OLD_RECOVERY_DIR / "task04_v5_u10_export_inventory_sha256.json"

RECOVERY_DIR = TASK04_ROOT / "status/v5_endpoint_recovery_protocol174"
PROTOCOL172_DOCUMENT = RECOVERY_DIR / "Protocol172.md"
PROTOCOL174_DOCUMENT = RECOVERY_DIR / "Protocol174.md"
ERRATUM = RECOVERY_DIR / "task04_v5_u10_export_hash_erratum_protocol174.json"
INVENTORY = RECOVERY_DIR / "task04_v5_u10_export_inventory_protocol174_corrected.json"
INVENTORY_DIGEST = RECOVERY_DIR / "task04_v5_u10_export_inventory_protocol174_corrected_sha256.json"
COMPATIBILITY_BUILDER = TASK04_ROOT / "runtime/v5_endpoint_recovery_protocol174_r3/task04_v5_build_compatibility_copy_protocol174_r4.py"
RECOVERY_WRAPPER = TASK04_ROOT / "runtime/v5_endpoint_recovery_protocol174_r3/task04_v5_endpoint_recovery_dispatch_protocol174_r4.py"
LAUNCHER_PATH = Path(__file__).resolve()

INPUTS_DIR = RECOVERY_DIR / "sealed_inputs_r4"
INPUT_MANIFEST = INPUTS_DIR / "task04_v5_endpoint_recovery_inputs_protocol174_r4.json"
INPUT_DIGEST = INPUTS_DIR / "task04_v5_endpoint_recovery_inputs_protocol174_r4_sha256.json"
PREFLIGHT_ATTESTATION = RECOVERY_DIR / "task04_v5_endpoint_recovery_preflight_protocol174.json"
AUTH_FILENAME = "TASK04_V5_U10_ENDPOINT_RECOVERY_AUTHORIZED_PROTOCOL174.json"
AUTH_DIGEST_FILENAME = "TASK04_V5_U10_ENDPOINT_RECOVERY_AUTHORIZED_PROTOCOL174_sha256.json"
AUTH_CANDIDATE_DIR = RECOVERY_DIR / "authorization_candidate"
AUTH_CANDIDATE = AUTH_CANDIDATE_DIR / AUTH_FILENAME
AUTH_CANDIDATE_DIGEST = AUTH_CANDIDATE_DIR / AUTH_DIGEST_FILENAME
AUTH_PATH = TASK04_ROOT / "status" / AUTH_FILENAME
AUTH_DIGEST = TASK04_ROOT / "status" / AUTH_DIGEST_FILENAME
CLAIMS_DIR = RECOVERY_DIR / "claims"

TRAIN_AUTH = TASK04_ROOT / "status/TASK04_LR_LOW_MODEL_CALL_AUTHORIZED_V5.json"
TRAIN_DISPATCH_CLAIM = TASK04_ROOT / "status/v5_dispatch/78c4f32dedf559f9/DISPATCH_CLAIM.json"
RUNTIME_ENV_SOURCE = BUNDLE_ROOT / "scripts/formal_v23/task04_lr_low_recovery171_runtime_env.py"
RUNTIME_ENV_CONTRACT = BUNDLE_ROOT / EVIDENCE_ROOT / "manifests/task04_lr_low_recovery171_runtime_environment_diff.json"
TASK03_PREFLIGHT = TASK04_ROOT / "preflight/task04_grpo_lr_low_u10_preflight.json"

CONDITION = "TASK04_GRPO_LR_LOW_U10"
TASK03_EVALUATOR_SHA256 = "f93b649863b0c9707d64cb61b7ddfdeade274ffd2c3ff5159d5dfb75d8db0476"
ENDPOINT_MANIFEST_SHA256 = "c533f7fc3df832e96ae40bad1c5e66f7ba5d9c2216cfc4c0edd3d5d1dc0a1864"
TRAIN_PARQUET_SHA256 = "bc060010aeefc86fb64609bcfaf927e63bffa7558fb3ce7dd6f6c5fb908161ff"
DISK_GUARD_BYTES = 1_100_000_000_000
MODEL_REQUEST_ENV_ALLOWLIST = {
    "PYTHONUNBUFFERED",
    "PYTORCH_CUDA_ALLOC_CONF",
    "TASK03_TRAINER_SOURCE",
    "TASK04_LR_ARM",
    "PYTHONPATH",
}

BOUND_PATHS = {
    "protocol172_training_closeout": PROTOCOL172_TRAINING_CLOSEOUT,
    "protocol172_document": PROTOCOL172_DOCUMENT,
    "protocol173_document": PROTOCOL173_DOCUMENT_OLD,
    "protocol173_fail_closed": PROTOCOL173_FAIL_CLOSED,
    "protocol173_inventory": PROTOCOL173_INVENTORY,
    "protocol173_inventory_digest": PROTOCOL173_INVENTORY_DIGEST,
    "protocol174_document": PROTOCOL174_DOCUMENT,
    "protocol174_erratum": ERRATUM,
    "u10_inventory": INVENTORY,
    "u10_inventory_digest": INVENTORY_DIGEST,
    "compatibility_builder": COMPATIBILITY_BUILDER,
    "compatibility_provenance": COMPAT_ROOT / "compatibility_provenance.json",
    "recovery_wrapper": RECOVERY_WRAPPER,
    "recovery_launcher": LAUNCHER_PATH,
    "task03_evaluator": TASK03_EVALUATOR,
    "endpoint_manifest": ENDPOINT_MANIFEST,
    "training_parquet": TRAIN_PARQUET,
    "training_authorization": TRAIN_AUTH,
    "training_dispatch_claim": TRAIN_DISPATCH_CLAIM,
    "runtime_environment_builder": RUNTIME_ENV_SOURCE,
    "runtime_environment_contract": RUNTIME_ENV_CONTRACT,
    "pinned_python": PINNED_PYTHON,
}
FROZEN_IDENTITY = {
    "protocol": 174,
    "condition": CONDITION,
    "scope": "one_frozen_endpoint_evaluation_only",
    "model_id": "Qwen3-8B",
    "model_path": str(COMPAT_POLICY),
    "source_u10_export": str(SOURCE_EXPORT),
    "endpoint_root": str(ENDPOINT_ROOT),
    "endpoint_manifest_sha256": ENDPOINT_MANIFEST_SHA256,
    "training_parquet_sha256": TRAIN_PARQUET_SHA256,
    "canonical_trajectories": 40,
    "horizon_turns": 8,
    "endpoint_evaluations": 1,
    "training": False,
    "resume": False,
    "retry": False,
    "high": False,
    "blind": False,
    "terminal_bench": False,
}
CLAIM_SCHEMA = "TASK04_V5_U10_ENDPOINT_EVAL_CLAIM_PROTOCOL174_V1"
AUTH_SCHEMA = "TASK04_V5_U10_ENDPOINT_RECOVERY_AUTH_PROTOCOL174_V1"
AUTH_STATUS = "TASK04_V5_U10_ENDPOINT_RECOVERY_AUTHORIZED_PROTOCOL174"


def sha256_bytes(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for chunk in iter(lambda: stream.read(4 * 1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def canonical_sha256(value: Any) -> str:
    encoded = json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=False).encode("utf-8")
    return sha256_bytes(encoded)


def read_json(path: Path) -> dict[str, Any]:
    value = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(value, dict):
        raise RuntimeError(f"expected JSON object: {path}")
    return value


def fsync_directory(path: Path) -> None:
    fd = os.open(path, os.O_RDONLY)
    try:
        os.fsync(fd)
    finally:
        os.close(fd)


def write_exclusive_json(path: Path, payload: dict[str, Any]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    encoded = (json.dumps(payload, sort_keys=True, indent=2, ensure_ascii=False) + "\n").encode("utf-8")
    fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o444)
    try:
        with os.fdopen(fd, "wb", closefd=False) as stream:
            stream.write(encoded)
            stream.flush()
            os.fsync(stream.fileno())
    finally:
        os.close(fd)
    fsync_directory(path.parent)


def verify_config_architecture_only(source: dict[str, Any], target: dict[str, Any]) -> None:
    if source.get("architectures") != ["FSDPQwen3ForCausalLM"]:
        raise RuntimeError("unexpected source U10 architecture metadata")
    if target.get("architectures") != ["Qwen3ForCausalLM"]:
        raise RuntimeError("compatibility config has unexpected architecture metadata")
    left = dict(source)
    right = dict(target)
    left.pop("architectures", None)
    right.pop("architectures", None)
    if left != right:
        raise RuntimeError("compatibility config differs beyond the allowlisted architectures field")


def load_digest_sidecar(path: Path, target_path: Path) -> dict[str, Any]:
    sidecar = read_json(path)
    raw = target_path.read_bytes()
    actual_raw = sha256_bytes(raw)
    actual_canonical = canonical_sha256(json.loads(raw.decode("utf-8")))
    if sidecar.get("path") != target_path.name:
        raise RuntimeError(f"digest sidecar path mismatch: {path}")
    if sidecar.get("raw_sha256") != actual_raw or sidecar.get("canonical_sha256") != actual_canonical:
        raise RuntimeError(f"digest sidecar verification failed: {target_path}")
    return sidecar


def verify_file_inventory(
    inventory: dict[str, Any], source_root: Path, target_root: Path, compatibility_config_sha256: str,
) -> dict[str, Any]:
    rows = inventory.get("files")
    if not isinstance(rows, list) or len(rows) != 17:
        raise RuntimeError("U10 inventory must contain exactly 17 files")
    expected_names = {str(row["path"]) for row in rows}
    if len(expected_names) != 17 or any(Path(name).name != name or name in {".", ".."} for name in expected_names):
        raise RuntimeError("duplicate U10 inventory paths")
    source_entries = list(source_root.iterdir())
    target_entries = list(target_root.iterdir())
    if any(not p.is_file() for p in source_entries) or any(not p.is_file() for p in target_entries):
        raise RuntimeError("nested directories and non-regular files are forbidden in export roots")
    observed_source = {p.name for p in source_entries}
    observed_target = {p.name for p in target_entries}
    if observed_source != expected_names or observed_target != expected_names:
        raise RuntimeError("source or compatibility export file set differs from frozen inventory")
    if any(p.is_symlink() for p in source_root.iterdir()) or any(p.is_symlink() for p in target_root.iterdir()):
        raise RuntimeError("symlinks are forbidden in U10 export/compatibility roots")

    rows_by_name = {str(row["path"]): row for row in rows}
    observed: list[dict[str, Any]] = []
    for name in sorted(expected_names):
        src = source_root / name
        dst = target_root / name
        row = rows_by_name[name]
        if src.stat().st_size != int(row["bytes"]) or sha256_file(src) != row["sha256"]:
            raise RuntimeError(f"immutable U10 source mismatch: {name}")
        target_sha = sha256_file(dst)
        if name == "config.json":
            verify_config_architecture_only(
                json.loads(src.read_text(encoding="utf-8")),
                json.loads(dst.read_text(encoding="utf-8")),
            )
            if not compatibility_config_sha256 or target_sha != compatibility_config_sha256:
                raise RuntimeError("compatibility config SHA256 differs from frozen provenance")
        else:
            if dst.stat().st_size != int(row["bytes"]):
                raise RuntimeError(f"compatibility copy size mismatch: {name}")
            if target_sha != row["sha256"]:
                raise RuntimeError(f"compatibility file is not byte-identical to U10 source: {name}")
        observed.append({"path": name, "bytes": dst.stat().st_size, "source_sha256": row["sha256"], "compatibility_sha256": target_sha})
    return {"file_count": len(observed), "files": observed}


def expected_input_paths() -> dict[str, str]:
    return {name: str(path) for name, path in BOUND_PATHS.items()}


def expected_binding_hashes() -> dict[str, str]:
    result: dict[str, str] = {}
    for name, path in BOUND_PATHS.items():
        if not path.is_file() or (name != "pinned_python" and path.is_symlink()):
            raise RuntimeError(f"Protocol174 bound input missing or symlinked ({name}): {path}")
        result[f"{name}_sha256"] = sha256_file(path)
    return result


def make_input_payload() -> dict[str, Any]:
    hashes = expected_binding_hashes()
    fixed_hashes = {
        "protocol172_training_closeout_sha256": "eb8eeb5c33b730275e53e957b87f8acf6b74535ce549db1dfd3640dc78041fd7",
        "protocol172_document_sha256": "7c4af73ffe733cb6ef2a5e70c4e4d5bcd895099606e36f23bdc326324de61a86",
        "protocol173_document_sha256": "d8bc7ea35ea731942fa6f7a9284ffe28073b5068552e7387163078b150b426e3",
        "protocol173_fail_closed_sha256": "e1f098100df958f590de03ede4b2d177ece180d01581f468c1fb65929929af6f",
        "protocol173_inventory_sha256": "ce9da8e14f69539cf475e8f93ade96ef7a6a5316e8c15ee41ccb8c1965ca143b",
        "protocol173_inventory_digest_sha256": "7ebda1041cd30729d68eb27f140de05207026176d6eb8c1051fb9a0b895f9c88",
        "protocol174_document_sha256": "b0bf744f88506c6a3ba5200272cd0d5428f875d2ea62ddcc26e6461a04ca84e9",
        "protocol174_erratum_sha256": "e565c509152df29294902a4fbdfecbd3e93679e6d56c3570b63213fa9c48b932",
        "u10_inventory_sha256": "9e9832dcf6bfd590b2f97bb903801f093673aed3f5e1fa3ea01444c85b252bf8",
        "u10_inventory_digest_sha256": "d400628913f5991aaad78ae21a35a9393d785e928f2efcf5a6283b30cad6e9e8",
        "training_authorization_sha256": "11a1d1f83ea46d32618b847de988bb62bd0bf3a22e2cc944be382c37fcac0a4d",
        "training_dispatch_claim_sha256": "b4ee9006fbca43024e31e78ed5024036a31e9fd820b3bbe367f4c19e14916461",
    }
    for name, expected in fixed_hashes.items():
        if hashes.get(name) != expected:
            raise RuntimeError(f"historical/frozen binding changed: {name}")
    if hashes["task03_evaluator_sha256"] != TASK03_EVALUATOR_SHA256:
        raise RuntimeError("pinned TASK03 evaluator SHA256 mismatch")
    if hashes["endpoint_manifest_sha256"] != ENDPOINT_MANIFEST_SHA256:
        raise RuntimeError("frozen endpoint manifest SHA256 mismatch")
    if hashes["training_parquet_sha256"] != TRAIN_PARQUET_SHA256:
        raise RuntimeError("frozen training Parquet SHA256 mismatch")
    return {
        "schema": "TASK04_V5_U10_ENDPOINT_RECOVERY_INPUTS_PROTOCOL174_V1",
        "status": "TASK04_V5_U10_ENDPOINT_RECOVERY_INPUTS_PROTOCOL174_FROZEN",
        "paths": expected_input_paths(),
        "binding_hashes": hashes,
        "identity": dict(FROZEN_IDENTITY),
    }


def write_raw_exclusive(path: Path, encoded: bytes, mode: int = 0o444) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, mode)
    try:
        with os.fdopen(fd, "wb", closefd=False) as stream:
            stream.write(encoded)
            stream.flush()
            os.fsync(stream.fileno())
    finally:
        os.close(fd)
    fsync_directory(path.parent)


def seal_inputs() -> dict[str, Any]:
    if INPUTS_DIR.exists() or list(RECOVERY_DIR.glob("sealed_inputs.stage.*")):
        raise RuntimeError("Protocol174 sealed input root/staging already exists; refusing overwrite")
    if AUTH_PATH.exists() or AUTH_CANDIDATE_DIR.exists() or CLAIMS_DIR.exists() or ENDPOINT_ROOT.exists():
        raise RuntimeError("authorization/claim/endpoint output already exists before input seal")
    host = host_audit(require_claim_absent=True, require_endpoint_absent=True)
    payload = make_input_payload()
    manifest_raw = (json.dumps(payload, sort_keys=True, indent=2, ensure_ascii=False) + "\n").encode("utf-8")
    sidecar = {
        "schema": "TASK04_V5_U10_ENDPOINT_RECOVERY_INPUTS_DIGEST_PROTOCOL174_V1",
        "status": "TASK04_V5_U10_ENDPOINT_RECOVERY_INPUTS_DIGEST_PROTOCOL174",
        "path": INPUT_MANIFEST.name,
        "raw_sha256": sha256_bytes(manifest_raw),
        "canonical_sha256": canonical_sha256(payload),
    }
    sidecar_raw = (json.dumps(sidecar, sort_keys=True, indent=2, ensure_ascii=False) + "\n").encode("utf-8")
    stage = RECOVERY_DIR / f"sealed_inputs.stage.{os.getpid()}"
    stage.mkdir(parents=False, exist_ok=False)
    write_raw_exclusive(stage / INPUT_MANIFEST.name, manifest_raw)
    write_raw_exclusive(stage / INPUT_DIGEST.name, sidecar_raw)
    stage_fd = os.open(stage, os.O_RDONLY)
    try:
        os.fsync(stage_fd)
    finally:
        os.close(stage_fd)
    os.rename(stage, INPUTS_DIR)
    root_fd = os.open(RECOVERY_DIR, os.O_RDONLY)
    try:
        os.fsync(root_fd)
    finally:
        os.close(root_fd)
    return {
        "status": "TASK04_V5_U10_ENDPOINT_RECOVERY_INPUTS_PROTOCOL174_SEALED",
        "host_audit": host,
        "input_manifest_raw_sha256": sidecar["raw_sha256"],
        "input_manifest_canonical_sha256": sidecar["canonical_sha256"],
        "input_digest_raw_sha256": sha256_bytes(sidecar_raw),
        "binding_hashes": payload["binding_hashes"],
    }


def validate_protocol173_zero_counters(fail_closed: dict[str, Any]) -> None:
    counters = fail_closed.get("counters")
    required = ("model_calls", "optimizer_updates", "critic_calls", "teacher_forwards")
    if not isinstance(counters, dict) or any(key not in counters for key in required):
        raise RuntimeError("Protocol173 fail-closed record lacks required zero-counter fields")
    if any(type(value) is not int or value != 0 for value in counters.values()):
        raise RuntimeError("Protocol173 fail-closed record contains a nonzero/non-integer counter")


def verify_inputs() -> tuple[dict[str, Any], dict[str, Any]]:
    input_digest = load_digest_sidecar(INPUT_DIGEST, INPUT_MANIFEST)
    inputs = read_json(INPUT_MANIFEST)
    if inputs.get("schema") != "TASK04_V5_U10_ENDPOINT_RECOVERY_INPUTS_PROTOCOL174_V1":
        raise RuntimeError("Protocol174 endpoint input manifest schema mismatch")
    if inputs.get("status") != "TASK04_V5_U10_ENDPOINT_RECOVERY_INPUTS_PROTOCOL174_FROZEN":
        raise RuntimeError("Protocol174 endpoint input manifest is not frozen")
    if inputs.get("paths") != expected_input_paths() or inputs.get("identity") != FROZEN_IDENTITY:
        raise RuntimeError("Protocol174 input paths/identity differ from frozen contract")
    actual_hashes = expected_binding_hashes()
    if inputs.get("binding_hashes") != actual_hashes:
        prior = inputs.get("binding_hashes", {})
        changed = sorted(key for key in set(prior) | set(actual_hashes) if prior.get(key) != actual_hashes.get(key))
        raise RuntimeError(f"Protocol174 bound input hash mismatch: {changed}")
    inventory = read_json(INVENTORY)
    if inventory.get("schema") != "TASK04_V5_U10_EXPORT_INVENTORY_PROTOCOL174_CORRECTED_V1":
        raise RuntimeError("corrected U10 inventory schema mismatch")
    if inventory.get("status") != "TASK04_V5_U10_EXPORT_INVENTORY_CORRECTED_PROTOCOL174":
        raise RuntimeError("corrected U10 inventory status mismatch")
    if inventory.get("forensic_gate_status") != "TASK04_V5_U10_SPECIAL_TOKENS_HASH_TRANSCRIPTION_ERROR_CONFIRMED":
        raise RuntimeError("Protocol174 forensic gate is not confirmed")
    corrected_digest = load_digest_sidecar(INVENTORY_DIGEST, INVENTORY)
    old_inventory = read_json(PROTOCOL173_INVENTORY)
    old_digest = load_digest_sidecar(PROTOCOL173_INVENTORY_DIGEST, PROTOCOL173_INVENTORY)
    old_row = next((row for row in old_inventory.get("files", []) if row.get("path") == "special_tokens_map.json"), None)
    corrected_row = next((row for row in inventory.get("files", []) if row.get("path") == "special_tokens_map.json"), None)
    if not isinstance(old_row, dict) or len(str(old_row.get("sha256", ""))) != 62:
        raise RuntimeError("historical Protocol173 malformed inventory record is not preserved")
    if not isinstance(corrected_row, dict) or corrected_row.get("sha256") != "76862e765266b85aa9459767e33cbaf13970f327a0e88d1c65846c2ddd3a1ecd":
        raise RuntimeError("corrected special_tokens_map.json digest differs from forensic result")
    erratum = read_json(ERRATUM)
    if erratum.get("status") != "TASK04_V5_U10_SPECIAL_TOKENS_HASH_TRANSCRIPTION_ERROR_CONFIRMED":
        raise RuntimeError("Protocol174 erratum forensic status mismatch")
    provenance = read_json(BOUND_PATHS["compatibility_provenance"])
    if provenance.get("schema") != "TASK04_V5_U10_COMPATIBILITY_PROVENANCE_PROTOCOL174_V1":
        raise RuntimeError("Protocol174 compatibility provenance schema mismatch")
    if provenance.get("status") != "TASK04_V5_U10_COMPATIBILITY_COPY_PROTOCOL174_PASS":
        raise RuntimeError("Protocol174 compatibility provenance is not PASS")
    if provenance.get("source_export") != str(SOURCE_EXPORT) or provenance.get("compatibility_policy") != str(COMPAT_POLICY):
        raise RuntimeError("Protocol174 compatibility provenance path mismatch")
    if provenance.get("u10_inventory_sha256") != inputs["binding_hashes"]["u10_inventory_sha256"]:
        raise RuntimeError("compatibility provenance does not bind corrected U10 inventory")
    if provenance.get("builder_script_sha256") != inputs["binding_hashes"]["compatibility_builder_sha256"]:
        raise RuntimeError("compatibility provenance does not bind Protocol174 builder")
    if inventory.get("source_export") != str(SOURCE_EXPORT) or inventory.get("file_count") != 17 or inventory.get("source_total_bytes") != 32_778_904_174:
        raise RuntimeError("corrected U10 inventory identity/size mismatch")
    copy_report = verify_file_inventory(inventory, SOURCE_EXPORT, COMPAT_POLICY, provenance.get("compatibility_config_sha256", ""))
    if provenance.get("verified_file_count") != 17 or provenance.get("files") != copy_report["files"]:
        raise RuntimeError("compatibility provenance/file verification mismatch")
    fail_closed = read_json(PROTOCOL173_FAIL_CLOSED)
    if fail_closed.get("status") != "TASK04_V5_U10_ENDPOINT_FAIL_CLOSED_PRECLAIM_INTEGRITY_MISMATCH":
        raise RuntimeError("Protocol173 fail-closed record status mismatch")
    validate_protocol173_zero_counters(fail_closed)
    return inputs, {
        "input_digest": input_digest, "corrected_digest": corrected_digest, "old_digest": old_digest,
        "inventory": inventory, "provenance": provenance, "copy_report": copy_report,
    }


def inputs_path(inputs: dict[str, Any], key: str) -> Path:
    value = inputs.get("paths", {}).get(key)
    if not isinstance(value, str):
        raise RuntimeError(f"Protocol174 input manifest lacks path {key}")
    return Path(value)


def build_evaluator_environment() -> dict[str, str]:
    spec = importlib.util.spec_from_file_location("task04_recovery171_runtime_env", RUNTIME_ENV_SOURCE)
    if spec is None or spec.loader is None:
        raise RuntimeError("cannot load pinned runtime environment builder")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    environment = module.build_trainer_environment(os.environ, bundle_root=BUNDLE_ROOT)
    if len(environment.get("PYTHONPATH", "").split(os.pathsep)) != 9:
        raise RuntimeError("frozen evaluator PYTHONPATH must have exactly 9 ordered entries")
    if environment.get("TASK04_LR_ARM") != "LR-LOW":
        raise RuntimeError("frozen evaluator environment is not LR-LOW")
    if environment.get("TASK03_TRAINER_SOURCE") != str(TASK03_ROOT / "runtime/turn_credit_pilot_train.py"):
        raise RuntimeError("TASK03 trainer source differs from frozen environment")
    return environment


def command(mode: str) -> list[str]:
    if mode == "preflight":
        return [str(PINNED_PYTHON), str(RECOVERY_WRAPPER), "--condition", CONDITION, "--preflight-only"]
    if mode == "run-eval":
        return [str(PINNED_PYTHON), str(RECOVERY_WRAPPER), "--condition", CONDITION, "--run-eval"]
    raise ValueError(f"unsupported mode: {mode}")


def host_audit(*, require_claim_absent: bool, require_endpoint_absent: bool = True) -> dict[str, Any]:
    host = socket.gethostname().split(".")[0]
    if host != "lh4090-node031":
        raise RuntimeError(f"Protocol174 endpoint must run on lh4090-node031, observed {host}")
    disk_free = shutil.disk_usage(TASK04_ROOT).free
    if disk_free < DISK_GUARD_BYTES:
        raise RuntimeError(f"1.1 TB disk guard failed: {disk_free} < {DISK_GUARD_BYTES}")
    result = subprocess.run(
        ["nvidia-smi", "--query-gpu=index,name,memory.used", "--format=csv,noheader,nounits"],
        check=True, capture_output=True, text=True,
    )
    gpu_rows = []
    for line in result.stdout.splitlines():
        fields = [part.strip() for part in line.split(",")]
        if len(fields) != 3:
            raise RuntimeError(f"cannot parse GPU row: {line}")
        gpu_rows.append({"index": int(fields[0]), "name": fields[1], "memory_used_mib": int(fields[2])})
    if len(gpu_rows) != 8 or any("RTX 4090" not in row["name"] or row["memory_used_mib"] > 64 for row in gpu_rows):
        raise RuntimeError(f"Protocol174 requires 8 idle RTX 4090 GPUs: {gpu_rows}")
    conflicts = []
    tokens = (
        "task03_eval.py",
        "task04_v5_endpoint_recovery_dispatch_protocol174.py",
        "task04_v5_endpoint_recovery_launcher_protocol174.py",
        "lr_low_recovery169_v5_endpoint",
        "TASK04_LR_LOW_MODEL_CALL",
    )
    for proc in Path("/proc").glob("[0-9]*/cmdline"):
        try:
            pid = int(proc.parent.name)
            if pid == os.getpid():
                continue
            cmdline = proc.read_bytes().replace(bytes([0]), b" ").decode("utf-8", errors="replace")
        except (OSError, ValueError):
            continue
        if any(token in cmdline for token in tokens):
            conflicts.append({"pid": pid, "cmdline": cmdline[:500]})
    if conflicts:
        raise RuntimeError(f"conflicting TASK03/TASK04 process found: {conflicts}")
    endpoint_absent = not ENDPOINT_ROOT.exists()
    claim_root_absent = not CLAIMS_DIR.exists()
    if require_endpoint_absent and not endpoint_absent:
        raise RuntimeError(f"endpoint output root already exists: {ENDPOINT_ROOT}")
    if require_claim_absent and not claim_root_absent:
        raise RuntimeError(f"Protocol174 claim root already exists: {CLAIMS_DIR}")
    return {
        "host": host,
        "observed_at_utc": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
        "disk_free_bytes": disk_free,
        "disk_guard_bytes": DISK_GUARD_BYTES,
        "disk_margin_bytes": disk_free - DISK_GUARD_BYTES,
        "gpus": gpu_rows,
        "conflicting_processes": conflicts,
        "endpoint_root_absent": endpoint_absent,
        "claim_root_absent": claim_root_absent,
    }


def validate_manifest_contract(inputs: dict[str, Any]) -> dict[str, Any]:
    manifest_bytes = ENDPOINT_MANIFEST.read_bytes()
    actual_sha = sha256_bytes(manifest_bytes)
    if actual_sha != ENDPOINT_MANIFEST_SHA256 or actual_sha != inputs["binding_hashes"]["endpoint_manifest_sha256"]:
        raise RuntimeError("frozen endpoint manifest SHA256 mismatch")
    manifest = json.loads(manifest_bytes.decode("utf-8"))
    evaluation = manifest.get("evaluation", {})
    if manifest.get("status") != "FROZEN_BEFORE_FIRST_N20_MODEL_CALL":
        raise RuntimeError("endpoint manifest status mismatch")
    if manifest.get("repository") != "Back2p/RLSD-Terminal":
        raise RuntimeError("endpoint manifest repository mismatch")
    if evaluation.get("trajectory_count") != 40 or evaluation.get("horizon_turns") != 8:
        raise RuntimeError("endpoint budget/H8 differs from frozen manifest")
    if evaluation.get("task_count") != 20 or evaluation.get("scope") != "IN_POOL_SAME_TASK_IDENTITIES_AS_TRAINING":
        raise RuntimeError("endpoint must remain the frozen 20-task in-pool grid")
    if evaluation.get("no_optimizer") is not True or evaluation.get("no_critic") is not True or evaluation.get("no_teacher") is not True:
        raise RuntimeError("frozen endpoint manifest permits forbidden training mechanisms")
    entries = manifest.get("entries", [])
    pairs = [(row.get("task_id"), row.get("eval_slot")) for row in entries]
    if len(entries) != 40 or len(set(pairs)) != 40:
        raise RuntimeError("frozen endpoint manifest is not a unique 40-key grid")
    by_task: dict[str, set[int]] = {}
    for row in entries:
        task_id, slot = row.get("task_id"), row.get("eval_slot")
        order, seed = row.get("n20_task_order"), row.get("eval_seed")
        if not isinstance(task_id, str) or not task_id or slot not in (0, 1):
            raise RuntimeError("endpoint manifest key has invalid task_id/slot")
        if not isinstance(order, int) or seed != 170000 + order * 10 + slot:
            raise RuntimeError(f"frozen eval seed formula mismatch for {task_id}/{slot}")
        by_task.setdefault(task_id, set()).add(slot)
    if len(by_task) != 20 or any(slots != {0, 1} for slots in by_task.values()):
        raise RuntimeError("frozen endpoint is not exactly 20 tasks x 2 slots")
    return {
        "manifest_sha256": actual_sha, "trajectory_count": 40, "horizon_turns": 8,
        "unique_keys": len(entries), "task_count": len(by_task), "scope": evaluation["scope"],
    }


def preflight() -> dict[str, Any]:
    inputs, verified = verify_inputs()
    host = host_audit(require_claim_absent=True, require_endpoint_absent=True)
    manifest = validate_manifest_contract(inputs)
    if not PINNED_PYTHON.is_file() or not os.access(PINNED_PYTHON, os.X_OK):
        raise RuntimeError("pinned Python executable is unavailable")
    if not RECOVERY_WRAPPER.is_file() or RECOVERY_WRAPPER.is_symlink():
        raise RuntimeError("Protocol174 LOW-only wrapper is missing or symlinked")
    if AUTH_PATH.exists() or AUTH_CANDIDATE_DIR.exists():
        raise RuntimeError("authorization already exists before preflight")
    if TASK03_PREFLIGHT.exists() or PREFLIGHT_ATTESTATION.exists():
        raise RuntimeError("preflight output already exists; refusing overwrite/rerun")
    env = build_evaluator_environment()
    probe = subprocess.run(command("preflight"), cwd=str(TASK04_ROOT), env=env, check=False, capture_output=True, text=True)
    if probe.returncode != 0:
        raise RuntimeError(f"frozen TASK03 evaluator model-free preflight failed ({probe.returncode}): {probe.stderr[-4000:]}")
    task03_report = read_json(TASK03_PREFLIGHT)
    if task03_report.get("status") != "TASK03_EVAL_MODEL_FREE_PREFLIGHT_PASS":
        raise RuntimeError("pinned TASK03 evaluator did not emit model-free PASS")
    if task03_report.get("evaluation_model_identity", {}).get("path") != str(COMPAT_POLICY):
        raise RuntimeError("pinned evaluator preflight used an unexpected model path")
    if task03_report.get("eval_trajectories") != 40:
        raise RuntimeError("pinned evaluator preflight did not attest 40 trajectories")
    adapter_probe = task03_report.get("adapter_probe", {})
    zero_keys = ("model_calls", "optimizer_updates", "critic_calls", "teacher_forwards")
    if adapter_probe.get("status") != "N20_TERMIGEN_ADAPTER_MODULE_MODEL_FREE_PASS" or any(adapter_probe.get(key) != 0 for key in zero_keys):
        raise RuntimeError("adapter probe was not zero-counter model-free PASS")
    if ENDPOINT_ROOT.exists() or CLAIMS_DIR.exists():
        raise RuntimeError("model-free preflight created endpoint output/claim state")
    attestation = {
        "schema": "TASK04_V5_U10_ENDPOINT_RECOVERY_PREFLIGHT_PROTOCOL174_V1",
        "status": "TASK04_V5_U10_ENDPOINT_RECOVERY_PREFLIGHT_PROTOCOL174_PASS",
        "observed_at_utc": host["observed_at_utc"],
        "host_audit": host,
        "manifest": manifest,
        "binding_hashes": inputs["binding_hashes"],
        "input_manifest_raw_sha256": verified["input_digest"]["raw_sha256"],
        "compatibility": {"file_count": verified["copy_report"]["file_count"], "files": verified["copy_report"]["files"]},
        "compatibility_provenance_sha256": inputs["binding_hashes"]["compatibility_provenance_sha256"],
        "recovery_wrapper_sha256": inputs["binding_hashes"]["recovery_wrapper_sha256"],
        "recovery_launcher_sha256": inputs["binding_hashes"]["recovery_launcher_sha256"],
        "task03_evaluator_sha256": TASK03_EVALUATOR_SHA256,
        "task03_evaluator_preflight_sha256": sha256_file(TASK03_PREFLIGHT),
        "task03_evaluator_preflight_status": task03_report["status"],
        "runtime_environment": {
            "python": str(PINNED_PYTHON),
            "pythonpath_entry_count": len(env["PYTHONPATH"].split(os.pathsep)),
            "task04_lr_arm": env["TASK04_LR_ARM"],
        },
        "endpoint_root_absent": True,
        "protocol174_claim_absent": True,
        "counters": {
            "model_calls": 0, "generation_trajectories": 0, "optimizer_updates": 0,
            "critic_calls": 0, "teacher_forwards": 0, "evaluation_trajectories": 0,
        },
    }
    write_exclusive_json(PREFLIGHT_ATTESTATION, attestation)
    return attestation

def expected_authorization_bindings(inputs: dict[str, Any]) -> dict[str, str]:
    input_digest = load_digest_sidecar(INPUT_DIGEST, INPUT_MANIFEST)
    if not PREFLIGHT_ATTESTATION.is_file() or PREFLIGHT_ATTESTATION.is_symlink():
        raise RuntimeError("Protocol174 preflight attestation is missing or symlinked")
    if not TASK03_PREFLIGHT.is_file() or TASK03_PREFLIGHT.is_symlink():
        raise RuntimeError("pinned evaluator preflight record is missing or symlinked")
    return {
        **inputs["binding_hashes"],
        "input_manifest_raw_sha256": sha256_file(INPUT_MANIFEST),
        "input_manifest_canonical_sha256": input_digest["canonical_sha256"],
        "input_digest_raw_sha256": sha256_file(INPUT_DIGEST),
        "preflight_attestation_sha256": sha256_file(PREFLIGHT_ATTESTATION),
        "task03_evaluator_preflight_sha256": sha256_file(TASK03_PREFLIGHT),
    }


def expected_auth_paths() -> dict[str, str]:
    return {
        "model": str(COMPAT_POLICY),
        "source_u10_export": str(SOURCE_EXPORT),
        "endpoint_root": str(ENDPOINT_ROOT),
        "endpoint_manifest": str(ENDPOINT_MANIFEST),
        "condition": CONDITION,
        "claim_root_pattern": str(CLAIMS_DIR / "AUTH_SHA256_PREFIX"),
    }


def validate_authorization(auth: dict[str, Any], *, inputs: dict[str, Any]) -> None:
    if auth.get("schema") != AUTH_SCHEMA or auth.get("status") != AUTH_STATUS or auth.get("protocol") != 174:
        raise RuntimeError("Protocol174 authorization identity mismatch")
    if auth.get("condition") != CONDITION or auth.get("scope") != "one_frozen_endpoint_evaluation_only":
        raise RuntimeError("Protocol174 authorization condition/scope mismatch")
    expected_flags = {
        "training": False, "training_rollouts": False, "optimizer_updates": False,
        "critic": False, "teacher": False, "resume": False, "training_dispatch": False,
        "high": False, "retry": False, "blind": False, "terminal_bench": False,
    }
    if auth.get("forbidden_or_zero") != expected_flags:
        raise RuntimeError("authorization widens endpoint-only scope")
    if auth.get("budget") != {"canonical_trajectories": 40, "horizon_turns": 8, "endpoint_evaluations": 1}:
        raise RuntimeError("Protocol174 endpoint budget mismatch")
    if auth.get("paths") != expected_auth_paths():
        raise RuntimeError("authorization paths differ from LOW-only Protocol174 contract")
    if auth.get("binding_hashes") != expected_authorization_bindings(inputs):
        raise RuntimeError("Protocol174 authorization binding set/value mismatch")
    host_snapshot = auth.get("host_snapshot")
    if not isinstance(host_snapshot, dict) or host_snapshot.get("host") != "lh4090-node031":
        raise RuntimeError("authorization candidate lacks its server host snapshot")


def seal_authorization_candidate() -> dict[str, Any]:
    inputs, _ = verify_inputs()
    host = host_audit(require_claim_absent=True, require_endpoint_absent=True)
    if not PREFLIGHT_ATTESTATION.is_file() or PREFLIGHT_ATTESTATION.is_symlink():
        raise RuntimeError("Protocol174 model-free preflight attestation missing")
    attestation = read_json(PREFLIGHT_ATTESTATION)
    expected_zero = {
        "model_calls": 0, "generation_trajectories": 0, "optimizer_updates": 0,
        "critic_calls": 0, "teacher_forwards": 0, "evaluation_trajectories": 0,
    }
    if attestation.get("status") != "TASK04_V5_U10_ENDPOINT_RECOVERY_PREFLIGHT_PROTOCOL174_PASS" or attestation.get("counters") != expected_zero:
        raise RuntimeError("Protocol174 model-free preflight did not pass with zero counters")
    if attestation.get("task03_evaluator_preflight_sha256") != sha256_file(TASK03_PREFLIGHT):
        raise RuntimeError("pinned evaluator preflight changed")
    if AUTH_CANDIDATE_DIR.exists() or AUTH_PATH.exists() or CLAIMS_DIR.exists() or ENDPOINT_ROOT.exists():
        raise RuntimeError("candidate auth, installed auth, claim or endpoint output already exists")
    payload = {
        "schema": AUTH_SCHEMA,
        "status": AUTH_STATUS,
        "protocol": 174,
        "condition": CONDITION,
        "scope": "one_frozen_endpoint_evaluation_only",
        "forbidden_or_zero": {
            "training": False, "training_rollouts": False, "optimizer_updates": False,
            "critic": False, "teacher": False, "resume": False, "training_dispatch": False,
            "high": False, "retry": False, "blind": False, "terminal_bench": False,
        },
        "budget": {"canonical_trajectories": 40, "horizon_turns": 8, "endpoint_evaluations": 1},
        "paths": expected_auth_paths(),
        "binding_hashes": expected_authorization_bindings(inputs),
        "host_snapshot": host,
    }
    raw = (json.dumps(payload, sort_keys=True, indent=2, ensure_ascii=False) + "\n").encode("utf-8")
    canonical_sha = canonical_sha256(payload)
    sidecar = {
        "schema": "TASK04_V5_U10_ENDPOINT_RECOVERY_AUTH_DIGEST_PROTOCOL174_V1",
        "status": "TASK04_V5_U10_ENDPOINT_RECOVERY_AUTH_DIGEST_PROTOCOL174",
        "path": AUTH_FILENAME,
        "raw_sha256": sha256_bytes(raw),
        "canonical_sha256": canonical_sha,
    }
    sidecar_raw = (json.dumps(sidecar, sort_keys=True, indent=2, ensure_ascii=False) + "\n").encode("utf-8")
    AUTH_CANDIDATE_DIR.mkdir(parents=False, exist_ok=False)
    fsync_directory(RECOVERY_DIR)
    write_raw_exclusive(AUTH_CANDIDATE, raw)
    write_raw_exclusive(AUTH_CANDIDATE_DIGEST, sidecar_raw)
    return {
        "status": "TASK04_V5_U10_ENDPOINT_AUTH_CANDIDATE_PROTOCOL174_SEALED",
        "host_audit": host,
        "authorization_raw_sha256": sidecar["raw_sha256"],
        "authorization_canonical_sha256": canonical_sha,
        "authorization_digest_raw_sha256": sha256_bytes(sidecar_raw),
        "binding_hashes": payload["binding_hashes"],
        "candidate_path": str(AUTH_CANDIDATE),
    }


def verify_endpoint_result(summary: dict[str, Any], trajectories_path: Path, manifest: dict[str, Any]) -> dict[str, Any]:
    expected_entries = manifest.get("entries", [])
    expected_by_key = {(row["task_id"], int(row["eval_slot"])): row for row in expected_entries}
    if len(expected_entries) != 40 or len(expected_by_key) != 40:
        raise RuntimeError("frozen endpoint manifest is not a unique 40-key set")
    rows = []
    with trajectories_path.open("r", encoding="utf-8") as stream:
        for line_no, line in enumerate(stream, 1):
            if line.strip():
                value = json.loads(line)
                if not isinstance(value, dict):
                    raise RuntimeError(f"endpoint trajectory row {line_no} is not an object")
                rows.append(value)
    if len(rows) != 40:
        raise RuntimeError(f"endpoint canonical trajectory row count is {len(rows)}, expected 40")
    observed = {}
    for row in rows:
        key = (row.get("task_id"), row.get("eval_slot"))
        if key in observed or key not in expected_by_key:
            raise RuntimeError(f"endpoint result identity duplicate/unexpected: {key}")
        expected = expected_by_key[key]
        if row.get("condition") != CONDITION:
            raise RuntimeError(f"endpoint result condition mismatch: {key}")
        for field in ("n20_task_order", "primary_family", "eval_seed", "source_tree_sha256", "sif_sha256", "student_prompt_sha256"):
            if row.get(field) != expected.get(field):
                raise RuntimeError(f"endpoint result manifest identity mismatch {field}: {key}")
        if row.get("reward") not in (0, 1) or row.get("runtime_failure_count") != 0:
            raise RuntimeError(f"endpoint result reward/runtime failure invalid: {key}")
        turn_count = row.get("turn_count")
        if not isinstance(turn_count, int) or not 1 <= turn_count <= 8:
            raise RuntimeError(f"endpoint result turn count invalid: {key}")
        if row.get("target_model_generation_requests") != turn_count:
            raise RuntimeError(f"endpoint request/turn count mismatch: {key}")
        if not isinstance(row.get("parser_failure_count"), int) or row["parser_failure_count"] < 0:
            raise RuntimeError(f"endpoint parser failure count invalid: {key}")
        if not isinstance(row.get("timeout_count"), int) or row["timeout_count"] < 0:
            raise RuntimeError(f"endpoint timeout count invalid: {key}")
        observed[key] = row
    if set(observed) != set(expected_by_key):
        raise RuntimeError("endpoint canonical identities do not exactly match frozen manifest")
    successes = sum(int(row["reward"]) for row in rows)
    if summary.get("status") != f"{CONDITION}_EVAL_COMPLETE":
        raise RuntimeError("endpoint summary does not report normal evaluator completion")
    if summary.get("condition") != CONDITION or summary.get("evaluation_manifest_sha256") != ENDPOINT_MANIFEST_SHA256:
        raise RuntimeError("endpoint summary condition/manifest binding mismatch")
    if summary.get("training_parquet_sha256") != TRAIN_PARQUET_SHA256:
        raise RuntimeError("endpoint summary training-data binding mismatch")
    if summary.get("completed_trajectories") != 40 or summary.get("target_trajectories") != 40:
        raise RuntimeError("endpoint summary trajectory count is not 40/40")
    if summary.get("success_count") != successes or summary.get("success_rate") != successes / 40:
        raise RuntimeError("endpoint summary reward aggregation mismatch")
    if summary.get("runtime_failure_count") != 0:
        raise RuntimeError("endpoint summary reports runtime failures")
    zero_fields = (
        "optimizer_updates", "critic_calls", "teacher_forwards",
        "blind_evaluation_trajectories", "formal_evaluation_trajectories", "terminal_bench_trajectories",
    )
    if any(summary.get(key) != 0 for key in zero_fields):
        raise RuntimeError("endpoint summary contains forbidden training/evaluation activity")
    if not isinstance(summary.get("model_calls"), int) or summary["model_calls"] < 40:
        raise RuntimeError("endpoint summary has implausible generation-request count")
    if summary.get("model_calls") != sum(int(row["target_model_generation_requests"]) for row in rows):
        raise RuntimeError("endpoint generation-request total differs from canonical trajectory rows")
    if summary.get("parser_failure_count") != sum(int(row["parser_failure_count"]) for row in rows):
        raise RuntimeError("endpoint parser-failure aggregation mismatch")
    if summary.get("timeout_count") != sum(int(row["timeout_count"]) for row in rows):
        raise RuntimeError("endpoint timeout aggregation mismatch")
    return {
        "canonical_trajectories": 40,
        "success_count": successes,
        "success_rate": successes / 40,
        "parser_failure_count": sum(int(row["parser_failure_count"]) for row in rows),
        "timeout_count": sum(int(row["timeout_count"]) for row in rows),
        "runtime_failure_count": 0,
        "target_model_generation_requests": sum(int(row["target_model_generation_requests"]) for row in rows),
        "identity_match": True,
    }

def create_endpoint_claim(auth_canonical_sha: str, payload: dict[str, Any]) -> Path:
    if len(auth_canonical_sha) != 64 or any(ch not in "0123456789abcdef" for ch in auth_canonical_sha):
        raise RuntimeError("invalid canonical authorization SHA256 for claim")
    if CLAIMS_DIR.exists() or CLAIMS_DIR.is_symlink():
        raise RuntimeError("Protocol174 claim root already exists; refusing retry/overwrite")
    if not RECOVERY_DIR.is_dir() or RECOVERY_DIR.is_symlink():
        raise RuntimeError("Protocol174 recovery root is missing or symlinked")
    CLAIMS_DIR.mkdir(parents=False, exist_ok=False)
    fsync_directory(RECOVERY_DIR)
    claim_root = CLAIMS_DIR / auth_canonical_sha[:16]
    claim_root.mkdir(parents=False, exist_ok=False)
    fsync_directory(CLAIMS_DIR)
    claim_path = claim_root / "ENDPOINT_EVAL_CLAIM.json"
    write_exclusive_json(claim_path, payload)
    return claim_path


def dispatch() -> int:
    inputs, _ = verify_inputs()
    host = host_audit(require_claim_absent=True, require_endpoint_absent=True)
    manifest_report = validate_manifest_contract(inputs)
    manifest = json.loads(ENDPOINT_MANIFEST.read_text(encoding="utf-8"))
    if not AUTH_PATH.is_file() or AUTH_PATH.is_symlink() or not AUTH_DIGEST.is_file() or AUTH_DIGEST.is_symlink():
        raise RuntimeError("reverse-verified Protocol174 authorization is not installed")
    if not AUTH_CANDIDATE.is_file() or AUTH_CANDIDATE.is_symlink() or AUTH_CANDIDATE.read_bytes() != AUTH_PATH.read_bytes():
        raise RuntimeError("installed authorization bytes differ from sealed candidate")
    auth_raw = AUTH_PATH.read_bytes()
    auth_value = json.loads(auth_raw.decode("utf-8"))
    auth_raw_sha = sha256_bytes(auth_raw)
    auth_canonical_sha = canonical_sha256(auth_value)
    auth_digest = load_digest_sidecar(AUTH_DIGEST, AUTH_PATH)
    if auth_digest.get("raw_sha256") != auth_raw_sha or auth_digest.get("canonical_sha256") != auth_canonical_sha:
        raise RuntimeError("Protocol174 authorization digest sidecar mismatch")
    validate_authorization(auth_value, inputs=inputs)
    if sha256_file(PREFLIGHT_ATTESTATION) != auth_value["binding_hashes"]["preflight_attestation_sha256"]:
        raise RuntimeError("Protocol174 model-free preflight attestation changed after authorization")
    if not TASK03_PREFLIGHT.is_file() or sha256_file(TASK03_PREFLIGHT) != auth_value["binding_hashes"]["task03_evaluator_preflight_sha256"]:
        raise RuntimeError("pinned evaluator's durable model-free preflight changed")
    if ENDPOINT_ROOT.exists() or CLAIMS_DIR.exists():
        raise RuntimeError("Protocol174 endpoint output/claim state already exists; refusing retry/resume")
    env = build_evaluator_environment()

    # This exclusive claim is the single endpoint-only consumption boundary.
    claim = {
        "schema": CLAIM_SCHEMA,
        "status": "ENDPOINT_EVAL_CLAIM",
        "claimed_at_utc": host["observed_at_utc"],
        "protocol": 174,
        "authorization_raw_sha256": auth_raw_sha,
        "authorization_canonical_sha256": auth_canonical_sha,
        "condition": CONDITION,
        "endpoint_manifest_sha256": ENDPOINT_MANIFEST_SHA256,
        "compatibility_model_path": str(COMPAT_POLICY),
        "endpoint_root": str(ENDPOINT_ROOT),
        "trajectory_budget": 40,
        "horizon_turns": 8,
        "counters_before_eval": {
            "model_calls": 0, "training_rollouts": 0, "optimizer_updates": 0,
            "critic_calls": 0, "teacher_forwards": 0, "endpoint_trajectories": 0,
        },
    }
    claim_path = create_endpoint_claim(auth_canonical_sha, claim)

    log_path = claim_root / "endpoint_eval_dispatch.log"
    evaluator_exit_code = None
    dispatch_error = None
    try:
        with log_path.open("xb", buffering=0) as log_stream:
            process = subprocess.run(command("run-eval"), cwd=str(TASK04_ROOT), env=env, stdout=log_stream, stderr=subprocess.STDOUT, check=False)
            os.fsync(log_stream.fileno())
        evaluator_exit_code = process.returncode
    except Exception as exc:
        dispatch_error = f"{type(exc).__name__}: {exc}"
        if log_path.exists():
            with log_path.open("ab", buffering=0) as stream:
                stream.flush()
                os.fsync(stream.fileno())

    summary_path = ENDPOINT_ROOT / "summary.json"
    trajectories_path = ENDPOINT_ROOT / "trajectories.jsonl"
    summary = read_json(summary_path) if summary_path.is_file() and not summary_path.is_symlink() else None
    validation = None
    validation_error = None
    if isinstance(summary, dict) and trajectories_path.is_file() and not trajectories_path.is_symlink():
        try:
            validation = verify_endpoint_result(summary, trajectories_path, manifest)
        except Exception as exc:
            validation_error = f"{type(exc).__name__}: {exc}"
    else:
        validation_error = "summary or canonical trajectories file missing"
    try:
        host_after = host_audit(require_claim_absent=False, require_endpoint_absent=False)
        host_after_error = None
    except Exception as exc:
        host_after = None
        host_after_error = f"{type(exc).__name__}: {exc}"
    result = {
        "schema": "TASK04_V5_U10_ENDPOINT_RECOVERY_RESULT_PROTOCOL174_V1",
        "status": "TASK04_V5_U10_ENDPOINT_SUCCESS_PROTOCOL174" if evaluator_exit_code == 0 and dispatch_error is None and validation is not None and validation_error is None else "TASK04_V5_U10_ENDPOINT_FAIL_CLOSED_PROTOCOL174",
        "protocol": 174,
        "authorization_raw_sha256": auth_raw_sha,
        "authorization_canonical_sha256": auth_canonical_sha,
        "claim_sha256": sha256_file(claim_path),
        "dispatch_log_sha256": sha256_file(log_path) if log_path.is_file() else None,
        "evaluator_exit_code": evaluator_exit_code,
        "dispatch_error": dispatch_error,
        "summary_sha256": sha256_file(summary_path) if summary_path.is_file() and not summary_path.is_symlink() else None,
        "trajectories_sha256": sha256_file(trajectories_path) if trajectories_path.is_file() and not trajectories_path.is_symlink() else None,
        "summary": summary,
        "canonical_validation": validation,
        "canonical_validation_error": validation_error,
        "manifest_validation": manifest_report,
        "host_after": host_after,
        "host_after_error": host_after_error,
        "retry_resume_or_second_dispatch": False,
        "training_rollouts": 0,
        "optimizer_updates": 0,
        "critic_calls": 0,
        "teacher_forwards": 0,
        "blind_evaluation_trajectories": 0,
        "formal_evaluation_trajectories": 0,
        "terminal_bench_trajectories": 0,
    }
    write_exclusive_json(claim_root / "ENDPOINT_EVAL_RESULT.json", result)
    return 0 if result["status"] == "TASK04_V5_U10_ENDPOINT_SUCCESS_PROTOCOL174" else 1

def main() -> int:
    parser = argparse.ArgumentParser()
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("--seal-inputs", action="store_true")
    mode.add_argument("--preflight", action="store_true")
    mode.add_argument("--seal-auth-candidate", action="store_true")
    mode.add_argument("--dispatch", action="store_true")
    args = parser.parse_args()
    try:
        if args.seal_inputs:
            report = seal_inputs()
            print(json.dumps(report, sort_keys=True, indent=2), flush=True)
            return 0
        if args.preflight:
            report = preflight()
            print(json.dumps(report, sort_keys=True, indent=2), flush=True)
            return 0
        if args.seal_auth_candidate:
            report = seal_authorization_candidate()
            print(json.dumps(report, sort_keys=True, indent=2), flush=True)
            return 0
        return dispatch()
    except Exception as exc:
        print(f"TASK04_V5_U10_ENDPOINT_RECOVERY_PROTOCOL174_BLOCKED: {type(exc).__name__}: {exc}", file=sys.stderr, flush=True)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
