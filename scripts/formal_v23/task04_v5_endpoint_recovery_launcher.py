#!/usr/bin/env python3
"""One-shot, stdlib-only dispatcher for the frozen TASK04 V5 U10 endpoint.

This program has no training path.  Its only model-bearing command is a single
frozen TASK03 evaluator invocation after an exclusive, fsynced endpoint claim.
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
FAIL_CLOSED_RECORD = TASK04_ROOT / "status/task04_v5_fail_closed_endpoint_path_mismatch.json"
TRAIN_AUTH = TASK04_ROOT / "status/TASK04_LR_LOW_MODEL_CALL_AUTHORIZED_V5.json"
TRAIN_DISPATCH_CLAIM = TASK04_ROOT / "status/v5_dispatch/78c4f32dedf559f9/DISPATCH_CLAIM.json"

RECOVERY_DIR = TASK04_ROOT / "status/v5_endpoint_recovery"
INPUT_MANIFEST = RECOVERY_DIR / "task04_v5_endpoint_recovery_inputs.json"
INPUT_DIGEST = RECOVERY_DIR / "task04_v5_endpoint_recovery_inputs_sha256.json"
PREFLIGHT_ATTESTATION = RECOVERY_DIR / "task04_v5_endpoint_recovery_preflight.json"
AUTH_PATH = TASK04_ROOT / "status/TASK04_V5_U10_ENDPOINT_RECOVERY_AUTHORIZED.json"
AUTH_DIGEST = TASK04_ROOT / "status/TASK04_V5_U10_ENDPOINT_RECOVERY_AUTHORIZED.sha256.json"
RECOVERY_WRAPPER = TASK04_ROOT / "runtime/v5_endpoint_recovery/task04_v5_endpoint_recovery_dispatch.py"
RUNTIME_ENV_SOURCE = BUNDLE_ROOT / EVIDENCE_ROOT / "runtime/task04_lr_low_recovery171_runtime_env.py"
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
    dir_fd = os.open(path.parent, os.O_RDONLY)
    try:
        os.fsync(dir_fd)
    finally:
        os.close(dir_fd)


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
        if dst.stat().st_size != int(row["bytes"]):
            raise RuntimeError(f"compatibility copy size mismatch: {name}")
        if name == "config.json":
            verify_config_architecture_only(
                json.loads(src.read_text(encoding="utf-8")),
                json.loads(dst.read_text(encoding="utf-8")),
            )
            if not compatibility_config_sha256 or target_sha != compatibility_config_sha256:
                raise RuntimeError("compatibility config SHA256 differs from frozen provenance")
        elif target_sha != row["sha256"]:
            raise RuntimeError(f"compatibility file is not byte-identical to U10 source: {name}")
        observed.append({"path": name, "bytes": dst.stat().st_size, "source_sha256": row["sha256"], "compatibility_sha256": target_sha})
    return {"file_count": len(observed), "files": observed}


def verify_inputs() -> tuple[dict[str, Any], dict[str, Any]]:
    input_digest = load_digest_sidecar(INPUT_DIGEST, INPUT_MANIFEST)
    inputs = read_json(INPUT_MANIFEST)
    if inputs.get("schema") != "TASK04_V5_U10_ENDPOINT_RECOVERY_INPUTS_V1":
        raise RuntimeError("unexpected endpoint input manifest schema")
    if inputs.get("status") != "TASK04_V5_U10_ENDPOINT_RECOVERY_INPUTS_FROZEN":
        raise RuntimeError("endpoint input manifest is not frozen")
    for name, expected_path, expected_sha in (
        ("protocol173", TASK04_ROOT / "status/v5_endpoint_recovery/Protocol173.md", inputs["binding_hashes"]["protocol173_sha256"]),
        ("fail_closed_record", FAIL_CLOSED_RECORD, inputs["binding_hashes"]["protocol172_fail_closed_record_sha256"]),
        ("task03_evaluator", TASK03_EVALUATOR, TASK03_EVALUATOR_SHA256),
        ("endpoint_manifest", ENDPOINT_MANIFEST, ENDPOINT_MANIFEST_SHA256),
        ("training_parquet", TRAIN_PARQUET, TRAIN_PARQUET_SHA256),
        ("recovery_wrapper", RECOVERY_WRAPPER, inputs["binding_hashes"]["recovery_wrapper_sha256"]),
        ("runtime_environment_builder", RUNTIME_ENV_SOURCE, inputs["binding_hashes"]["runtime_environment_builder_sha256"]),
        ("runtime_environment_contract", RUNTIME_ENV_CONTRACT, inputs["binding_hashes"]["runtime_environment_contract_sha256"]),
        ("training_authorization", TRAIN_AUTH, inputs["binding_hashes"]["training_authorization_raw_sha256"]),
        ("training_dispatch_claim", TRAIN_DISPATCH_CLAIM, inputs["binding_hashes"]["training_dispatch_claim_sha256"]),
    ):
        if not expected_path.is_file() or expected_path.is_symlink():
            raise RuntimeError(f"required bound file missing or symlinked ({name}): {expected_path}")
        if sha256_file(expected_path) != expected_sha:
            raise RuntimeError(f"SHA256 mismatch for {name}: {expected_path}")

    if sha256_file(PINNED_PYTHON) != inputs["binding_hashes"]["pinned_python_sha256"]:
        raise RuntimeError("pinned Python executable SHA256 mismatch")
    if sha256_file(inputs_path(inputs, "u10_inventory_path")) != inputs["binding_hashes"]["u10_inventory_sha256"]:
        raise RuntimeError("U10 export inventory SHA256 mismatch")
    if sha256_file(inputs_path(inputs, "compatibility_provenance_path")) != inputs["binding_hashes"]["compatibility_provenance_sha256"]:
        raise RuntimeError("compatibility provenance SHA256 mismatch")

    inventory = read_json(inputs_path(inputs, "u10_inventory_path"))
    provenance = read_json(inputs_path(inputs, "compatibility_provenance_path"))
    if provenance.get("status") != "TASK04_V5_U10_COMPATIBILITY_COPY_PASS":
        raise RuntimeError("compatibility provenance is not PASS")
    if provenance.get("source_export") != str(SOURCE_EXPORT) or provenance.get("compatibility_policy") != str(COMPAT_POLICY):
        raise RuntimeError("compatibility provenance paths do not match the frozen mapping")
    if provenance.get("u10_inventory_sha256") != inputs["binding_hashes"]["u10_inventory_sha256"]:
        raise RuntimeError("compatibility provenance does not bind the U10 inventory")
    if inventory.get("source_export") != str(SOURCE_EXPORT) or inventory.get("file_count") != 17:
        raise RuntimeError("unexpected U10 export inventory identity")
    if inventory.get("source_total_bytes") != 32_778_904_174:
        raise RuntimeError("unexpected U10 source export byte count")
    copy_report = verify_file_inventory(
        inventory, SOURCE_EXPORT, COMPAT_POLICY, provenance.get("compatibility_config_sha256", "")
    )
    if provenance.get("verified_file_count") != copy_report["file_count"]:
        raise RuntimeError("compatibility provenance file count mismatch")
    if provenance.get("files") != copy_report["files"]:
        raise RuntimeError("compatibility copy no longer matches frozen provenance")

    # The U10 source's original V5 evidence must remain immutable and training-only.
    fail_closed = read_json(FAIL_CLOSED_RECORD)
    if fail_closed.get("status") != "TASK04_V5_FAIL_CLOSED_ENDPOINT_PATH_MISMATCH":
        raise RuntimeError("unexpected Protocol172 fail-closed record status")
    if fail_closed.get("u10_export", {}).get("file_count") != 17 or fail_closed.get("u10_export", {}).get("total_bytes") != 32_778_904_174:
        raise RuntimeError("fail-closed record U10 inventory summary mismatch")
    if fail_closed.get("endpoint_closeout", {}).get("canonical_endpoint_trajectories") != "0/40":
        raise RuntimeError("Protocol172 must remain endpoint-not-started")
    if fail_closed.get("endpoint_closeout", {}).get("optimizer_updates_during_endpoint") != 0:
        raise RuntimeError("Protocol172 endpoint optimizer count is not zero")
    return inputs, {"input_digest": input_digest, "inventory": inventory, "provenance": provenance, "copy_report": copy_report}


def inputs_path(inputs: dict[str, Any], key: str) -> Path:
    value = inputs.get("paths", {}).get(key)
    if not isinstance(value, str):
        raise RuntimeError(f"input manifest lacks path {key}")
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


def host_audit(*, require_claim_absent: bool) -> dict[str, Any]:
    host = socket.gethostname().split(".")[0]
    if host != "lh4090-node031":
        raise RuntimeError(f"endpoint must run on lh4090-node031, observed {host}")
    disk_free = shutil.disk_usage(TASK04_ROOT).free
    if disk_free < DISK_GUARD_BYTES:
        raise RuntimeError(f"disk guard failed: {disk_free} < {DISK_GUARD_BYTES}")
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
        raise RuntimeError(f"8 idle RTX 4090 GPUs are required: {gpu_rows}")

    conflicts = []
    for proc in Path("/proc").glob("[0-9]*/cmdline"):
        try:
            pid = int(proc.parent.name)
            if pid == os.getpid():
                continue
            cmdline = proc.read_bytes().replace(b"\0", b" ").decode("utf-8", errors="replace")
        except (OSError, ValueError):
            continue
        if any(token in cmdline for token in ("task03_eval.py", "task04_v5_endpoint_recovery_dispatch.py", "lr_low_recovery169_v5_endpoint")):
            conflicts.append({"pid": pid, "cmdline": cmdline[:500]})
    if conflicts:
        raise RuntimeError(f"conflicting TASK03/TASK04 evaluation process found: {conflicts}")
    if ENDPOINT_ROOT.exists():
        raise RuntimeError(f"endpoint output root already exists: {ENDPOINT_ROOT}")
    if require_claim_absent and (RECOVERY_DIR / "claims").exists():
        raise RuntimeError("endpoint claim root already exists; refusing another evaluation")
    return {
        "host": host,
        "observed_at_utc": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
        "disk_free_bytes": disk_free,
        "disk_guard_bytes": DISK_GUARD_BYTES,
        "disk_margin_bytes": disk_free - DISK_GUARD_BYTES,
        "gpus": gpu_rows,
        "conflicting_processes": conflicts,
        "endpoint_root_absent": True,
        "claim_root_absent": not (RECOVERY_DIR / "claims").exists(),
    }


def validate_manifest_contract(inputs: dict[str, Any]) -> dict[str, Any]:
    manifest_bytes = ENDPOINT_MANIFEST.read_bytes()
    if sha256_bytes(manifest_bytes) != ENDPOINT_MANIFEST_SHA256:
        raise RuntimeError("frozen endpoint manifest SHA256 mismatch")
    manifest = json.loads(manifest_bytes.decode("utf-8"))
    evaluation = manifest.get("evaluation", {})
    if manifest.get("status") != "FROZEN_BEFORE_FIRST_N20_MODEL_CALL":
        raise RuntimeError("endpoint manifest status mismatch")
    if evaluation.get("trajectory_count") != 40 or evaluation.get("horizon_turns") != 8:
        raise RuntimeError("endpoint budget/H8 differs from frozen manifest")
    if evaluation.get("no_optimizer") is not True or evaluation.get("no_critic") is not True or evaluation.get("no_teacher") is not True:
        raise RuntimeError("frozen endpoint manifest permits a forbidden training mechanism")
    entries = manifest.get("entries", [])
    if len(entries) != 40 or len({(row.get("task_id"), row.get("eval_slot")) for row in entries}) != 40:
        raise RuntimeError("frozen endpoint manifest is not a unique 40-key grid")
    return {"manifest_sha256": ENDPOINT_MANIFEST_SHA256, "trajectory_count": 40, "horizon_turns": 8, "unique_keys": len(entries)}


def preflight() -> dict[str, Any]:
    inputs, verified = verify_inputs()
    host = host_audit(require_claim_absent=True)
    manifest = validate_manifest_contract(inputs)
    if not PINNED_PYTHON.is_file() or not os.access(PINNED_PYTHON, os.X_OK):
        raise RuntimeError("pinned Python executable is unavailable")
    if not RECOVERY_WRAPPER.is_file() or RECOVERY_WRAPPER.is_symlink():
        raise RuntimeError("recovery wrapper is missing or symlinked")
    if TASK03_PREFLIGHT.exists() or PREFLIGHT_ATTESTATION.exists():
        raise RuntimeError("preflight output already exists; refusing overwrite/rerun")
    env = build_evaluator_environment()
    args = command("preflight")
    probe = subprocess.run(args, cwd=str(TASK04_ROOT), env=env, check=False, capture_output=True, text=True)
    if probe.returncode != 0:
        raise RuntimeError(f"frozen evaluator model-free preflight failed ({probe.returncode}): {probe.stderr[-4000:]}")
    task03_report = read_json(TASK03_PREFLIGHT)
    if task03_report.get("status") != "TASK03_EVAL_MODEL_FREE_PREFLIGHT_PASS":
        raise RuntimeError("pinned TASK03 evaluator did not emit PASS")
    if task03_report.get("evaluation_model_identity", {}).get("path") != str(COMPAT_POLICY):
        raise RuntimeError("pinned evaluator preflight used an unexpected model path")
    if task03_report.get("eval_trajectories") != 40:
        raise RuntimeError("pinned evaluator preflight did not attest 40 trajectories")
    adapter_probe = task03_report.get("adapter_probe", {})
    if adapter_probe.get("status") != "N20_TERMIGEN_ADAPTER_MODULE_MODEL_FREE_PASS" or any(adapter_probe.get(k) != 0 for k in ("model_calls", "optimizer_updates", "critic_calls", "teacher_forwards")):
        raise RuntimeError("adapter probe was not model-free PASS")
    if ENDPOINT_ROOT.exists() or (RECOVERY_DIR / "claims").exists():
        raise RuntimeError("preflight unexpectedly created endpoint output/claim state")

    attestation = {
        "schema": "TASK04_V5_U10_ENDPOINT_RECOVERY_PREFLIGHT_V1",
        "status": "TASK04_V5_U10_ENDPOINT_RECOVERY_PREFLIGHT_PASS",
        "observed_at_utc": host["observed_at_utc"],
        "host_audit": host,
        "manifest": manifest,
        "bindings": inputs["binding_hashes"],
        "input_manifest_raw_sha256": verified["input_digest"]["raw_sha256"],
        "compatibility": {"file_count": verified["copy_report"]["file_count"], "files": verified["copy_report"]["files"]},
        "recovery_wrapper_sha256": inputs["binding_hashes"]["recovery_wrapper_sha256"],
        "task03_evaluator_sha256": TASK03_EVALUATOR_SHA256,
        "task03_evaluator_preflight_sha256": sha256_file(TASK03_PREFLIGHT),
        "task03_evaluator_preflight_status": task03_report["status"],
        "runtime_environment": {"python": str(PINNED_PYTHON), "pythonpath_entry_count": len(env["PYTHONPATH"].split(os.pathsep)), "task04_lr_arm": env["TASK04_LR_ARM"]},
        "endpoint_root_absent": True,
        "claim_absent": True,
        "counters": {"model_calls": 0, "generation_trajectories": 0, "optimizer_updates": 0, "critic_calls": 0, "teacher_forwards": 0, "evaluation_trajectories": 0},
    }
    write_exclusive_json(PREFLIGHT_ATTESTATION, attestation)
    return attestation


def validate_authorization(
    auth: dict[str, Any], *, raw_sha: str, canonical_sha: str, inputs: dict[str, Any],
    input_manifest_sha256: str | None = None, preflight_attestation_sha256: str | None = None,
) -> None:
    if auth.get("schema") != "TASK04_V5_U10_ENDPOINT_RECOVERY_AUTH_V1" or auth.get("status") != "TASK04_V5_U10_ENDPOINT_RECOVERY_AUTHORIZED":
        raise RuntimeError("endpoint recovery authorization schema/status mismatch")
    if auth.get("condition") != CONDITION or auth.get("scope") != "one_frozen_endpoint_evaluation_only":
        raise RuntimeError("authorization condition/scope mismatch")
    expected_flags = {
        "training": False, "training_rollouts": False, "optimizer_updates": False,
        "critic": False, "teacher": False, "resume": False, "training_dispatch": False,
        "high": False, "retry": False, "blind": False, "terminal_bench": False,
    }
    if auth.get("forbidden_or_zero") != expected_flags:
        raise RuntimeError("authorization widens endpoint-only scope")
    if auth.get("budget") != {"canonical_trajectories": 40, "horizon_turns": 8, "endpoint_evaluations": 1}:
        raise RuntimeError("endpoint authorization budget mismatch")
    if auth.get("paths", {}).get("model") != str(COMPAT_POLICY) or auth.get("paths", {}).get("endpoint_root") != str(ENDPOINT_ROOT):
        raise RuntimeError("authorization model/output path mismatch")
    expected_bindings = dict(inputs["binding_hashes"])
    expected_bindings["input_manifest_sha256"] = input_manifest_sha256 or sha256_file(INPUT_MANIFEST)
    expected_bindings["preflight_attestation_sha256"] = preflight_attestation_sha256 or sha256_file(PREFLIGHT_ATTESTATION)
    if auth.get("binding_hashes") != expected_bindings:
        raise RuntimeError("endpoint authorization binding set or values differ from verified inputs")


def dispatch() -> int:
    inputs, _ = verify_inputs()
    host = host_audit(require_claim_absent=True)
    validate_manifest_contract(inputs)
    auth_raw = AUTH_PATH.read_bytes()
    auth_raw_sha = sha256_bytes(auth_raw)
    auth_value = json.loads(auth_raw.decode("utf-8"))
    auth_canonical_sha = canonical_sha256(auth_value)
    auth_digest = load_digest_sidecar(AUTH_DIGEST, AUTH_PATH)
    if auth_digest.get("raw_sha256") != auth_raw_sha or auth_digest.get("canonical_sha256") != auth_canonical_sha:
        raise RuntimeError("reverse-verified authorization digest sidecar mismatch")
    validate_authorization(
        auth_value, raw_sha=auth_raw_sha, canonical_sha=auth_canonical_sha, inputs=inputs,
        input_manifest_sha256=sha256_file(INPUT_MANIFEST),
        preflight_attestation_sha256=sha256_file(PREFLIGHT_ATTESTATION),
    )
    if sha256_file(PREFLIGHT_ATTESTATION) != auth_value["binding_hashes"]["preflight_attestation_sha256"]:
        raise RuntimeError("model-free preflight attestation changed after authorization")
    if not TASK03_PREFLIGHT.is_file() or sha256_file(TASK03_PREFLIGHT) != auth_value["binding_hashes"]["task03_evaluator_preflight_sha256"]:
        raise RuntimeError("pinned evaluator's durable preflight changed")
    if ENDPOINT_ROOT.exists():
        raise RuntimeError("endpoint root already exists; refusing retry or resume")

    env = build_evaluator_environment()
    claim_root = RECOVERY_DIR / "claims" / auth_canonical_sha[:16]
    claim_path = claim_root / "ENDPOINT_EVAL_CLAIM.json"
    if claim_root.exists() or claim_path.exists():
        raise RuntimeError("endpoint evaluation claim already exists; refusing retry")
    claim_root.mkdir(parents=True, exist_ok=False)
    claim = {
        "schema": "TASK04_V5_U10_ENDPOINT_EVAL_CLAIM_V1",
        "status": "ENDPOINT_EVAL_CLAIM",
        "claimed_at_utc": host["observed_at_utc"],
        "authorization_raw_sha256": auth_raw_sha,
        "authorization_canonical_sha256": auth_canonical_sha,
        "condition": CONDITION,
        "endpoint_manifest_sha256": ENDPOINT_MANIFEST_SHA256,
        "compatibility_model_path": str(COMPAT_POLICY),
        "endpoint_root": str(ENDPOINT_ROOT),
        "trajectory_budget": 40,
        "horizon_turns": 8,
        "counters_before_eval": {"training_rollouts": 0, "optimizer_updates": 0, "critic_calls": 0, "teacher_forwards": 0, "endpoint_trajectories": 0},
    }
    write_exclusive_json(claim_path, claim)
    log_path = claim_root / "endpoint_eval_dispatch.log"
    args = command("run-eval")
    with log_path.open("xb", buffering=0) as log_stream:
        process = subprocess.run(args, cwd=str(TASK04_ROOT), env=env, stdout=log_stream, stderr=subprocess.STDOUT, check=False)
        os.fsync(log_stream.fileno())
    summary_path = ENDPOINT_ROOT / "summary.json"
    summary = read_json(summary_path) if summary_path.is_file() else None
    result = {
        "schema": "TASK04_V5_U10_ENDPOINT_RECOVERY_RESULT_V1",
        "status": "TASK04_V5_U10_ENDPOINT_SUCCESS" if process.returncode == 0 and isinstance(summary, dict) and summary.get("completed_trajectories") == 40 and summary.get("target_trajectories") == 40 else "TASK04_V5_U10_ENDPOINT_FAIL_CLOSED",
        "authorization_raw_sha256": auth_raw_sha,
        "authorization_canonical_sha256": auth_canonical_sha,
        "claim_sha256": sha256_file(claim_path),
        "dispatch_log_sha256": sha256_file(log_path),
        "evaluator_exit_code": process.returncode,
        "summary_sha256": sha256_file(summary_path) if summary_path.is_file() else None,
        "summary": summary,
        "host_after": host_audit(require_claim_absent=False),
        "retry_resume_or_second_dispatch": False,
    }
    result_path = claim_root / "ENDPOINT_EVAL_RESULT.json"
    write_exclusive_json(result_path, result)
    return 0 if result["status"] == "TASK04_V5_U10_ENDPOINT_SUCCESS" else 1


def main() -> int:
    parser = argparse.ArgumentParser()
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("--preflight", action="store_true")
    mode.add_argument("--dispatch", action="store_true")
    args = parser.parse_args()
    try:
        if args.preflight:
            report = preflight()
            print(json.dumps(report, sort_keys=True, indent=2), flush=True)
            return 0
        return dispatch()
    except Exception as exc:
        print(f"TASK04_V5_U10_ENDPOINT_RECOVERY_BLOCKED: {type(exc).__name__}: {exc}", file=sys.stderr, flush=True)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
