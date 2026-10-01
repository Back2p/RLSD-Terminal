#!/usr/bin/env python3
"""Protocol175 one-shot endpoint-only launcher; stdlib-only before armed GO."""

from __future__ import annotations

import argparse
import hashlib
import importlib.util
import json
import os
import select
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
P174_RUNTIME = TASK04_ROOT / "runtime/v5_endpoint_recovery_protocol174_r5"
P174_LAUNCHER = P174_RUNTIME / "task04_v5_endpoint_recovery_launcher_protocol174_r5.py"
P174_WRAPPER = P174_RUNTIME / "task04_v5_endpoint_recovery_dispatch_protocol174_r5.py"
P174_LAUNCHER_SHA256 = "33e587708169a95b45145126ee139a83ea0a607eed64c4ee14538b1a463a6679"
P174_WRAPPER_SHA256 = "6d65404312f97e327b644d94801cf95c01af895a5d6956f8d9aee54ff858d835"

EVIDENCE_ROOT = Path("docs/evidence/formal_v23_weekly_task04_grpo_lr_20260929_build01")
P175_RUNTIME = Path(__file__).resolve().parent
P175_ROOT = TASK04_ROOT / "status/v5_endpoint_recovery_protocol175"
P175_DOCUMENT = P175_RUNTIME / "Protocol175.md"
SOURCE_SEAL = P175_ROOT / "task04_v5_endpoint_protocol175_source_seal.json"
DESCRIPTOR_STEM = "TASK04_V5_ENDPOINT_EXECUTION_DESCRIPTOR_PROTOCOL175"
REHEARSAL_STEM = "REAL_COMMAND_ARMED_REHEARSAL_PROTOCOL175"
DISK_GUARD_BYTES = 1_100_000_000_000

SOURCE_FILES = {
    "protocol": (P175_DOCUMENT, "Protocol175.md"),
    "launcher": (P175_RUNTIME / "task04_v5_endpoint_recovery_launcher_protocol175.py", "task04_v5_endpoint_recovery_launcher_protocol175.py"),
    "armed_executor": (P175_RUNTIME / "task04_v5_endpoint_armed_exec_protocol175.py", "task04_v5_endpoint_armed_exec_protocol175.py"),
    "tests": (P175_RUNTIME / "test_task04_v5_endpoint_protocol175.py", "test_task04_v5_endpoint_protocol175.py"),
    "p174_launcher": (P174_LAUNCHER, "task04_v5_endpoint_recovery_launcher_protocol174_r5.py"),
    "p174_wrapper": (P174_WRAPPER, "task04_v5_endpoint_recovery_dispatch_protocol174_r5.py"),
}

CONDITION = "TASK04_GRPO_LR_LOW_U10"
TASK03_EVALUATOR_SHA256 = "f93b649863b0c9707d64cb61b7ddfdeade274ffd2c3ff5159d5dfb75d8db0476"
ENDPOINT_MANIFEST_SHA256 = "c533f7fc3df832e96ae40bad1c5e66f7ba5d9c2216cfc4c0edd3d5d1dc0a1864"
TRAIN_PARQUET_SHA256 = "bc060010aeefc86fb64609bcfaf927e63bffa7558fb3ce7dd6f6c5fb908161ff"
U10_INVENTORY_SHA256 = "9e9832dcf6bfd590b2f97bb903801f093673aed3f5e1fa3ea01444c85b252bf8"
U10_INVENTORY_DIGEST_SHA256 = "d400628913f5991aaad78ae21a35a9393d785e928f2efcf5a6283b30cad6e9e8"
COMPATIBILITY_PROVENANCE_SHA256 = "aeda4e25b0b751baa8076433e279b03d79eecc5f4aa48cf87ef9c0e84abe3a63"
P174_AUTH_RAW_SHA256 = "9c13f4e6344744c488e8bcf30ebc1767f425a8c02693bf2871e01d98b78adb22"
P174_AUTH_CANONICAL_SHA256 = "5bac94731bc8a73b1b74eacc5c149cb569faeb15a700eb9ab222e81eefd25058"
P174_CLAIM_SHA256 = "27104af32e43b5d37cb82db02c8feb8d8bdd78a1cc6cc593afbd8ac41e208a30"
P174_FAIL_CLOSED_SHA256 = "c6aaafd8d2136bcc72cf467ee1dc49d6c3007fec9347b0ce2e5644512921a9de"
P174_ERRATUM_SHA256 = "5fad1cd5683053b1fefcfbd313dffd849b1691f1ba908e94dfbdd8d080e0f941"
P174_CLAIM_REL = Path("status/v5_endpoint_recovery_protocol174/claims/5bac94731bc8a73b/ENDPOINT_EVAL_CLAIM.json")
P174_FAIL_CLOSED_REL = Path("status/v5_endpoint_recovery_protocol174/claims/5bac94731bc8a73b/POST_CLAIM_FAIL_CLOSED_PROTOCOL174.json")
P174_ERRATUM_REL = Path("status/v5_endpoint_recovery_protocol174/claims/5bac94731bc8a73b/POST_CLAIM_FAIL_CLOSED_ERRATUM_PROTOCOL174.json")
P174_AUTH_REL = Path("status/v5_endpoint_recovery_protocol174/authorization_candidate/TASK04_V5_U10_ENDPOINT_RECOVERY_AUTHORIZED_PROTOCOL174.json")

SAFE_ENV_VALUE_KEYS = {
    "PATH", "HOME", "LANG", "LC_ALL", "PYTHONPATH", "PYTHONUNBUFFERED",
    "PYTORCH_CUDA_ALLOC_CONF", "TASK03_TRAINER_SOURCE", "TASK04_LR_ARM",
}
SENSITIVE_ENV_NAME_PARTS = ("token", "secret", "password", "credential", "api_key", "access_key")


def sha256_bytes(raw: bytes) -> str:
    return hashlib.sha256(raw).hexdigest()


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for block in iter(lambda: stream.read(4 * 1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest()


def canonical_sha256(value: Any) -> str:
    return sha256_bytes(json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=False).encode("utf-8"))


def read_json(path: Path) -> dict[str, Any]:
    if path.is_symlink() or not path.is_file():
        raise RuntimeError(f"required JSON missing or symlinked: {path}")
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


def write_exclusive_bytes(path: Path, raw: bytes, mode: int = 0o444) -> None:
    if not path.parent.is_dir() or path.parent.is_symlink():
        raise RuntimeError(f"artifact parent must already exist and be a real directory: {path.parent}")
    flags = os.O_WRONLY | os.O_CREAT | os.O_EXCL
    if hasattr(os, "O_NOFOLLOW"):
        flags |= os.O_NOFOLLOW
    fd = os.open(path, flags, mode)
    try:
        with os.fdopen(fd, "wb", closefd=False) as stream:
            stream.write(raw)
            stream.flush()
            os.fsync(stream.fileno())
    finally:
        os.close(fd)
    fsync_directory(path.parent)


def write_exclusive_json(path: Path, payload: dict[str, Any], mode: int = 0o444) -> str:
    raw = (json.dumps(payload, sort_keys=True, indent=2, ensure_ascii=False) + "\n").encode("utf-8")
    write_exclusive_bytes(path, raw, mode=mode)
    return sha256_bytes(raw)


def create_status_layout() -> None:
    if P175_ROOT.is_symlink() or not P175_ROOT.is_dir():
        raise RuntimeError("Protocol175 status root must be pre-created as a real directory")
    for name in ("preclaim", "logs", "ready_to_evaluate", "authorization_candidate", "authorization"):
        child = P175_ROOT / name
        if child.exists():
            if child.is_symlink() or not child.is_dir():
                raise RuntimeError(f"Protocol175 status child has unsafe type: {child}")
        else:
            child.mkdir()
            fsync_directory(P175_ROOT)


def load_p174_helper() -> Any:
    if P174_LAUNCHER.is_symlink() or not P174_LAUNCHER.is_file():
        raise RuntimeError("pinned Protocol174 helper launcher is missing or symlinked")
    if sha256_file(P174_LAUNCHER) != P174_LAUNCHER_SHA256:
        raise RuntimeError("pinned Protocol174 helper launcher SHA256 mismatch")
    spec = importlib.util.spec_from_file_location("task04_pinned_protocol174_r5_helper", P174_LAUNCHER)
    if spec is None or spec.loader is None:
        raise RuntimeError("cannot import pinned Protocol174 stdlib helper")
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module
    spec.loader.exec_module(module)
    return module


def source_seal_path_for_commit(commit_sha: str) -> Path:
    if len(commit_sha) != 40 or any(ch not in "0123456789abcdef" for ch in commit_sha):
        raise RuntimeError("source commit SHA must be 40 lowercase hex characters")
    return P175_ROOT / f"task04_v5_endpoint_protocol175_source_seal_{commit_sha[:12]}.json"


def descriptor_public_path_for_commit(commit_sha: str) -> Path:
    if len(commit_sha) != 40 or any(ch not in "0123456789abcdef" for ch in commit_sha):
        raise RuntimeError("source commit SHA must be 40 lowercase hex characters")
    return P175_ROOT / f"{DESCRIPTOR_STEM}_PUBLIC_{commit_sha[:12]}.json"


def verify_source_seal() -> dict[str, Any]:
    seal_paths = []
    if SOURCE_SEAL.exists() or SOURCE_SEAL.is_symlink():
        seal_paths.append(SOURCE_SEAL)
    seal_paths.extend(sorted(P175_ROOT.glob("task04_v5_endpoint_protocol175_source_seal_*.json")))
    matches = []
    for seal_path in seal_paths:
        seal = read_json(seal_path)
        if seal.get("schema") != "TASK04_V5_ENDPOINT_PROTOCOL175_SOURCE_SEAL_V1":
            raise RuntimeError(f"Protocol175 source seal schema mismatch: {seal_path}")
        if seal.get("status") != "TASK04_V5_ENDPOINT_PROTOCOL175_SOURCE_REVERSE_VERIFIED":
            raise RuntimeError(f"Protocol175 source seal is not reverse-verified: {seal_path}")
        if seal.get("repository") != "Back2p/RLSD-Terminal" or seal.get("branch") != "main":
            raise RuntimeError(f"Protocol175 source seal repo/branch mismatch: {seal_path}")
        commit = seal.get("source_commit_sha")
        if not isinstance(commit, str) or len(commit) != 40 or any(ch not in "0123456789abcdef" for ch in commit):
            raise RuntimeError(f"Protocol175 source commit SHA is malformed: {seal_path}")
        records = seal.get("files")
        if not isinstance(records, dict) or set(records) != set(SOURCE_FILES):
            raise RuntimeError(f"Protocol175 source seal file set mismatch: {seal_path}")
        actual = {}
        matches_current_sources = True
        for key, (path, expected_name) in SOURCE_FILES.items():
            row = records[key]
            if not isinstance(row, dict) or row.get("server_filename") != expected_name:
                raise RuntimeError(f"Protocol175 source seal filename mismatch: {key}")
            expected_sha = row.get("sha256")
            if not isinstance(expected_sha, str) or len(expected_sha) != 64:
                raise RuntimeError(f"Protocol175 source seal SHA malformed: {key}")
            if path.is_symlink() or not path.is_file():
                raise RuntimeError(f"Protocol175 sealed source missing or symlinked: {key}")
            actual_sha = sha256_file(path)
            actual[key] = actual_sha
            matches_current_sources = matches_current_sources and actual_sha == expected_sha
        if matches_current_sources:
            matches.append({"source_commit_sha": commit, "files": actual, "source_seal_sha256": sha256_file(seal_path), "source_seal_path": str(seal_path)})
    if len(matches) != 1:
        raise RuntimeError(f"Protocol175 requires exactly one source seal matching the deployed bytes; matches={len(matches)}")
    return matches[0]


def verify_p174_history(helper: Any) -> tuple[dict[str, Any], dict[str, Any], dict[str, str]]:
    inputs, verified = helper.verify_inputs()
    p174_claim = TASK04_ROOT / P174_CLAIM_REL
    p174_fail = TASK04_ROOT / P174_FAIL_CLOSED_REL
    p174_erratum = TASK04_ROOT / P174_ERRATUM_REL
    p174_auth = TASK04_ROOT / P174_AUTH_REL
    fixed = {
        "protocol174_authorization_raw_sha256": (p174_auth, P174_AUTH_RAW_SHA256),
        "protocol174_claim_sha256": (p174_claim, P174_CLAIM_SHA256),
        "protocol174_post_claim_fail_closed_sha256": (p174_fail, P174_FAIL_CLOSED_SHA256),
        "protocol174_post_claim_erratum_sha256": (p174_erratum, P174_ERRATUM_SHA256),
    }
    hashes: dict[str, str] = {}
    for key, (path, expected) in fixed.items():
        actual = sha256_file(path)
        if actual != expected:
            raise RuntimeError(f"immutable Protocol174 evidence hash mismatch: {key}")
        hashes[key] = actual
    claim = read_json(p174_claim)
    fail = read_json(p174_fail)
    erratum = read_json(p174_erratum)
    auth_raw = p174_auth.read_bytes()
    auth = json.loads(auth_raw.decode("utf-8"))
    if claim.get("status") != "ENDPOINT_EVAL_CLAIM" or claim.get("protocol") != 174:
        raise RuntimeError("Protocol174 claim identity changed")
    if claim.get("authorization_raw_sha256") != sha256_bytes(auth_raw):
        raise RuntimeError("Protocol174 claim no longer binds preserved auth bytes")
    if helper.canonical_sha256(auth) != P174_AUTH_CANONICAL_SHA256:
        raise RuntimeError("Protocol174 canonical auth identity mismatch")
    if fail.get("status") != "TASK04_V5_U10_ENDPOINT_FAIL_CLOSED_PROTOCOL174":
        raise RuntimeError("Protocol174 post-claim fail-closed record status mismatch")
    if fail.get("claim_sha256") != P174_CLAIM_SHA256 or fail.get("evaluator_subprocess_invoked") is not False:
        raise RuntimeError("Protocol174 fail-closed record no longer matches the terminal event")
    if fail.get("retry_resume_or_second_dispatch") is not False or fail.get("actual_canonical_trajectories") != 0:
        raise RuntimeError("Protocol174 terminal record claims forbidden retry or output")
    if erratum.get("status") != "TASK04_V5_U10_ENDPOINT_FAIL_CLOSED_ERRATUM_PROTOCOL174":
        raise RuntimeError("Protocol174 exact-error erratum status mismatch")
    if erratum.get("original_record_sha256") != P174_FAIL_CLOSED_SHA256:
        raise RuntimeError("Protocol174 exact-error erratum binding mismatch")
    hashes.update({
        "protocol174_document_sha256": inputs["binding_hashes"]["protocol174_document_sha256"],
        "protocol174_corrected_u10_inventory_sha256": inputs["binding_hashes"]["u10_inventory_sha256"],
        "protocol174_compatibility_provenance_sha256": inputs["binding_hashes"]["compatibility_provenance_sha256"],
        "protocol172_training_closeout_sha256": inputs["binding_hashes"]["protocol172_training_closeout_sha256"],
        "protocol173_fail_closed_sha256": inputs["binding_hashes"]["protocol173_fail_closed_sha256"],
    })
    return inputs, verified, hashes


def host_audit(*, allowed_pids: set[int] | None = None, require_endpoint_absent: bool = True) -> dict[str, Any]:
    allowed = {os.getpid(), *(allowed_pids or set())}
    hostname = socket.gethostname().split(".")[0]
    if hostname != "lh4090-node031":
        raise RuntimeError(f"Protocol175 requires lh4090-node031, observed {hostname}")
    disk_free = shutil.disk_usage(TASK04_ROOT).free
    if disk_free < DISK_GUARD_BYTES:
        raise RuntimeError(f"1.1 TB disk guard failed: free={disk_free}, guard={DISK_GUARD_BYTES}")
    gpu = subprocess.run(
        ["nvidia-smi", "--query-gpu=index,name,memory.used", "--format=csv,noheader,nounits"],
        check=True, capture_output=True, text=True,
    )
    gpu_rows = []
    for line in gpu.stdout.splitlines():
        fields = [part.strip() for part in line.split(",")]
        if len(fields) != 3:
            raise RuntimeError(f"cannot parse GPU row: {line}")
        gpu_rows.append({"index": int(fields[0]), "name": fields[1], "memory_used_mib": int(fields[2])})
    if len(gpu_rows) != 8 or any("RTX 4090" not in row["name"] or row["memory_used_mib"] > 64 for row in gpu_rows):
        raise RuntimeError(f"eight-GPU idle gate failed: {gpu_rows}")

    forbidden_tokens = (
        "task03_eval.py",
        "turn_credit_pilot_train.py",
        "task04_train_bootstrap.py",
        "launch_task04_lr_low_recovery",
        "task04_v5_endpoint_recovery_launcher_protocol172",
        "task04_v5_endpoint_recovery_launcher_protocol173",
        "task04_v5_endpoint_recovery_launcher_protocol174",
        "task04_lr_low_recovery",
    )
    conflicts = []
    for proc in Path("/proc").glob("[0-9]*/cmdline"):
        try:
            pid = int(proc.parent.name)
            if pid in allowed:
                continue
            cmd = proc.read_bytes().replace(bytes([0]), b" ").decode("utf-8", errors="replace")
        except (OSError, ValueError):
            continue
        if any(token in cmd for token in forbidden_tokens):
            conflicts.append({"pid": pid, "cmdline_prefix": cmd[:400]})
    if conflicts:
        raise RuntimeError(f"conflicting TASK03/TASK04 process found; leave it untouched and stop: {conflicts}")
    endpoint_absent = not endpoint_root().exists() and not endpoint_root().is_symlink()
    if require_endpoint_absent and not endpoint_absent:
        raise RuntimeError(f"frozen endpoint root already exists: {endpoint_root()}")
    return {
        "host": hostname,
        "observed_at_utc": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
        "disk_free_bytes": disk_free,
        "disk_guard_bytes": DISK_GUARD_BYTES,
        "disk_margin_bytes": disk_free - DISK_GUARD_BYTES,
        "gpus": gpu_rows,
        "conflicting_processes": conflicts,
        "allowed_pids": sorted(allowed),
        "endpoint_root_absent": endpoint_absent,
    }


def endpoint_root() -> Path:
    return TASK04_ROOT / "runs/lr_low_recovery169_v5_endpoint"


def descriptor_path(source_commit: str) -> Path:
    return P175_ROOT / f"{DESCRIPTOR_STEM}_{source_commit[:12]}.json"


def rehearsal_path(source_commit: str) -> Path:
    return P175_ROOT / f"{REHEARSAL_STEM}_{source_commit[:12]}.json"


def auth_candidate_paths(source_commit: str) -> tuple[Path, Path]:
    directory = P175_ROOT / "authorization_candidate" / source_commit[:12]
    filename = "TASK04_V5_U10_ENDPOINT_RECOVERY_AUTHORIZED_PROTOCOL175.json"
    return directory / filename, directory / f"{filename[:-5]}_sha256.json"


def auth_install_paths(source_commit: str) -> tuple[Path, Path]:
    directory = P175_ROOT / "authorization" / source_commit[:12]
    filename = "TASK04_V5_U10_ENDPOINT_RECOVERY_AUTHORIZED_PROTOCOL175.json"
    return directory / filename, directory / f"{filename[:-5]}_sha256.json"


def claim_paths(auth_canonical_sha256: str) -> tuple[Path, Path]:
    root = P175_ROOT / "claims" / auth_canonical_sha256[:16]
    return root / "ENDPOINT_EVAL_CLAIM_PROTOCOL175.json", root / "ENDPOINT_EVAL_RESULT_PROTOCOL175.json"


def environment_metadata(environment: dict[str, str]) -> dict[str, Any]:
    if any(not isinstance(k, str) or not isinstance(v, str) for k, v in environment.items()):
        raise RuntimeError("evaluator environment contains non-string entries")
    rows = {}
    for key in sorted(environment):
        value = environment[key]
        row: dict[str, Any] = {"sha256": sha256_bytes(value.encode("utf-8")), "byte_length": len(value.encode("utf-8"))}
        if key in SAFE_ENV_VALUE_KEYS:
            row["value"] = value
        if any(part in key.lower() for part in SENSITIVE_ENV_NAME_PARTS):
            row.pop("value", None)
            row["sensitive_name"] = True
        rows[key] = row
    return {"keys": sorted(environment), "entries": rows, "canonical_sha256": canonical_sha256(environment)}


def validate_environment(environment: dict[str, str], helper: Any) -> None:
    expected_path = [
        str(helper.BUNDLE_ROOT / helper.EVIDENCE_ROOT / "runtime"),
        str(helper.TASK03_ROOT / "runtime"),
        str(helper.TASK03_ROOT / "runtime/terminal_overlay"),
        "/mnt/data/ywj/formal_v23_monday_n36_pilot_20260926/execution_20260926_982f06d/row_alignment_recovery_143_v1/skyrl-train",
        "/mnt/data/ywj/formal_v23_monday_n36_pilot_20260926/execution_20260926_982f06d/repo/scripts",
        "/mnt/data/ywj/formal_v23_monday_n36_pilot_20260926/recovery/post_incident_n20_20260927/runtime_overlay_main9bf2198/scripts",
        "/mnt/data/ywj/formal_v23_monday_n36_pilot_20260926/recovery/post_incident_n20_20260927/model_free_runtime_qualification_attempt2/repo/src",
        "/mnt/data/ywj/rlsd_terminal_runtime08/tmp/skyrl-upstream/skyrl-train",
        "/mnt/data/ywj/rlsd_terminal_runtime08/tmp/skyrl-upstream/skyrl-gym",
    ]
    if environment.get("PYTHONPATH", "").split(os.pathsep) != expected_path:
        raise RuntimeError("Protocol175 changed the frozen ordered nine-entry PYTHONPATH")
    fixed = {
        "PYTHONUNBUFFERED": "1",
        "PYTORCH_CUDA_ALLOC_CONF": "expandable_segments:True",
        "TASK04_LR_ARM": "LR-LOW",
        "TASK03_TRAINER_SOURCE": str(helper.TASK03_ROOT / "runtime/turn_credit_pilot_train.py"),
    }
    if any(environment.get(key) != value for key, value in fixed.items()):
        raise RuntimeError("Protocol175 evaluator environment differs from the frozen Protocol174 runtime")


def verify_source_files() -> dict[str, str]:
    result = {}
    for key, (path, _) in SOURCE_FILES.items():
        if path.is_symlink() or not path.is_file():
            raise RuntimeError(f"Protocol175 source missing or symlinked: {key}")
        result[key] = sha256_file(path)
    if result["p174_launcher"] != P174_LAUNCHER_SHA256 or result["p174_wrapper"] != P174_WRAPPER_SHA256:
        raise RuntimeError("Protocol174 pinned source binding changed")
    return result


def build_descriptor_payload(helper: Any, source: dict[str, Any], history: dict[str, str]) -> dict[str, Any]:
    inputs, verified, _ = verify_p174_history(helper)
    manifest_report = helper.validate_manifest_contract(inputs)
    environment = helper.build_evaluator_environment()
    validate_environment(environment, helper)
    argv = helper.command("run-eval")
    expected_argv = [str(PINNED_PYTHON), str(P174_WRAPPER), "--condition", CONDITION, "--run-eval"]
    if argv != expected_argv:
        raise RuntimeError(f"prepared evaluator argv differs from exact frozen command: {argv}")
    if not PINNED_PYTHON.is_file() or not os.access(PINNED_PYTHON, os.X_OK):
        raise RuntimeError("pinned Python executable unavailable")
    if sha256_file(PINNED_PYTHON) != inputs["binding_hashes"]["pinned_python_sha256"]:
        raise RuntimeError("pinned Python bytes differ from Protocol174 input binding")
    if sha256_file(helper.TASK03_EVALUATOR) != TASK03_EVALUATOR_SHA256:
        raise RuntimeError("pinned TASK03 evaluator bytes changed")
    if sha256_file(helper.ENDPOINT_MANIFEST) != ENDPOINT_MANIFEST_SHA256:
        raise RuntimeError("frozen endpoint manifest bytes changed")
    if sha256_file(helper.TRAIN_PARQUET) != TRAIN_PARQUET_SHA256:
        raise RuntimeError("frozen N20 training parquet bytes changed")
    source_hashes = verify_source_files()
    return {
        "schema": "TASK04_V5_ENDPOINT_EXECUTION_DESCRIPTOR_PROTOCOL175_V1",
        "status": "TASK04_V5_ENDPOINT_EXECUTION_DESCRIPTOR_PROTOCOL175_FROZEN",
        "source_commit_sha": source["source_commit_sha"],
        "source_seal_sha256": source["source_seal_sha256"],
        "source_hashes": source_hashes,
        "protocol174_binding_hashes": history,
        "protocol174_input_manifest_sha256": sha256_file(helper.INPUT_MANIFEST),
        "protocol174_input_digest_sha256": sha256_file(helper.INPUT_DIGEST),
        "condition": CONDITION,
        "model_id": "Qwen3-8B",
        "model_path": str(helper.COMPAT_POLICY),
        "endpoint_root": str(helper.ENDPOINT_ROOT),
        "endpoint_manifest_path": str(helper.ENDPOINT_MANIFEST),
        "endpoint_manifest_sha256": ENDPOINT_MANIFEST_SHA256,
        "training_parquet_path": str(helper.TRAIN_PARQUET),
        "training_parquet_sha256": TRAIN_PARQUET_SHA256,
        "horizon_turns": 8,
        "canonical_trajectories": 40,
        "task_count": 20,
        "manifest_validation": manifest_report,
        "executable": argv[0],
        "argv": argv,
        "cwd": str(TASK04_ROOT),
        "environment": environment,
        "environment_metadata": environment_metadata(environment),
        "environment_sha256": canonical_sha256(environment),
        "model_calls": 0,
        "endpoint_trajectories": 0,
    }


def verify_descriptor(helper: Any, source: dict[str, Any]) -> tuple[dict[str, Any], Path, str]:
    path = descriptor_path(source["source_commit_sha"])
    descriptor = read_json(path)
    expected_source_hashes = verify_source_files()
    if descriptor.get("schema") != "TASK04_V5_ENDPOINT_EXECUTION_DESCRIPTOR_PROTOCOL175_V1":
        raise RuntimeError("Protocol175 execution descriptor schema mismatch")
    if descriptor.get("status") != "TASK04_V5_ENDPOINT_EXECUTION_DESCRIPTOR_PROTOCOL175_FROZEN":
        raise RuntimeError("Protocol175 execution descriptor is not frozen")
    if descriptor.get("source_commit_sha") != source["source_commit_sha"] or descriptor.get("source_seal_sha256") != source["source_seal_sha256"]:
        raise RuntimeError("execution descriptor source seal binding mismatch")
    if descriptor.get("source_hashes") != expected_source_hashes:
        raise RuntimeError("execution descriptor source hash set/value changed")
    if descriptor.get("condition") != CONDITION or descriptor.get("model_id") != "Qwen3-8B":
        raise RuntimeError("execution descriptor condition/model mismatch")
    if descriptor.get("model_path") != str(helper.COMPAT_POLICY) or descriptor.get("endpoint_root") != str(helper.ENDPOINT_ROOT):
        raise RuntimeError("execution descriptor model/output path mismatch")
    if descriptor.get("endpoint_manifest_sha256") != ENDPOINT_MANIFEST_SHA256 or descriptor.get("training_parquet_sha256") != TRAIN_PARQUET_SHA256:
        raise RuntimeError("execution descriptor frozen input hash mismatch")
    if descriptor.get("horizon_turns") != 8 or descriptor.get("canonical_trajectories") != 40 or descriptor.get("task_count") != 20:
        raise RuntimeError("execution descriptor budget mismatch")
    if descriptor.get("executable") != str(PINNED_PYTHON):
        raise RuntimeError("execution descriptor executable changed")
    if descriptor.get("argv") != [str(PINNED_PYTHON), str(P174_WRAPPER), "--condition", CONDITION, "--run-eval"]:
        raise RuntimeError("execution descriptor argv changed")
    if descriptor.get("cwd") != str(TASK04_ROOT):
        raise RuntimeError("execution descriptor cwd changed")
    environment = descriptor.get("environment")
    if not isinstance(environment, dict):
        raise RuntimeError("execution descriptor environment missing")
    validate_environment(environment, helper)
    metadata = environment_metadata(environment)
    if descriptor.get("environment_metadata") != metadata or descriptor.get("environment_sha256") != canonical_sha256(environment):
        raise RuntimeError("execution descriptor environment integrity mismatch")
    _, verified, history = verify_p174_history(helper)
    if descriptor.get("protocol174_binding_hashes") != history:
        raise RuntimeError("execution descriptor Protocol174 evidence bindings changed")
    if descriptor.get("protocol174_input_manifest_sha256") != sha256_file(helper.INPUT_MANIFEST) or descriptor.get("protocol174_input_digest_sha256") != sha256_file(helper.INPUT_DIGEST):
        raise RuntimeError("execution descriptor Protocol174 sealed input binding changed")
    raw_sha = sha256_file(path)
    return descriptor, path, raw_sha


def seal_descriptor() -> dict[str, Any]:
    create_status_layout()
    source = verify_source_seal()
    helper = load_p174_helper()
    _, _, history = verify_p174_history(helper)
    host = host_audit(require_endpoint_absent=True)
    if (P175_ROOT / "claims").exists() or endpoint_root().exists():
        raise RuntimeError("Protocol175 claim/output state exists before descriptor seal")
    path = descriptor_path(source["source_commit_sha"])
    public_path = descriptor_public_path_for_commit(source["source_commit_sha"])
    if path.exists() or path.is_symlink() or public_path.exists() or public_path.is_symlink():
        raise RuntimeError("Protocol175 descriptor or public digest already exists; preserve and stop")
    payload = build_descriptor_payload(helper, source, history)
    raw = (json.dumps(payload, sort_keys=True, indent=2, ensure_ascii=False) + "\n").encode("utf-8")
    # Private server-only descriptor includes the exact evaluator environment.
    write_exclusive_bytes(path, raw, mode=0o400)
    public = {
        "schema": "TASK04_V5_ENDPOINT_EXECUTION_DESCRIPTOR_PROTOCOL175_PUBLIC_V1",
        "status": "TASK04_V5_ENDPOINT_EXECUTION_DESCRIPTOR_PROTOCOL175_PUBLIC_HASH_SEALED",
        "source_commit_sha": source["source_commit_sha"],
        "descriptor_filename": path.name,
        "descriptor_sha256": sha256_bytes(raw),
        "environment_metadata": payload["environment_metadata"],
        "environment_sha256": payload["environment_sha256"],
        "executable": payload["executable"],
        "argv": payload["argv"],
        "cwd": payload["cwd"],
        "condition": payload["condition"],
        "model_path": payload["model_path"],
        "endpoint_root": payload["endpoint_root"],
        "endpoint_manifest_sha256": ENDPOINT_MANIFEST_SHA256,
        "training_parquet_sha256": TRAIN_PARQUET_SHA256,
        "model_calls": 0,
        "endpoint_trajectories": 0,
        "host_audit": host,
        "private_environment_values_uploaded": False,
    }
    public_sha = write_exclusive_json(public_path, public)
    return {"status": public["status"], "descriptor_path": str(path), "descriptor_sha256": public["descriptor_sha256"], "public_record_sha256": public_sha, "host_audit": host}


def spawn_armed_child(descriptor_file: Path, descriptor: dict[str, Any], log_fd: int | None = None) -> dict[str, Any]:
    ready_r, ready_w = os.pipe()
    go_r, go_w = os.pipe()
    exec_r, exec_w = os.pipe()
    child_env = {"PATH": os.environ.get("PATH", "/usr/bin:/bin"), "PYTHONUNBUFFERED": "1"}
    child_argv = [
        str(PINNED_PYTHON),
        str(P175_RUNTIME / "task04_v5_endpoint_armed_exec_protocol175.py"),
        "--descriptor", str(descriptor_file),
        "--descriptor-sha256", sha256_file(descriptor_file),
        "--ready-fd", str(ready_w),
        "--go-fd", str(go_r),
        "--exec-error-fd", str(exec_w),
    ]
    stdout = log_fd if log_fd is not None else subprocess.DEVNULL
    process = subprocess.Popen(
        child_argv,
        cwd=descriptor["cwd"],
        env=child_env,
        stdin=subprocess.DEVNULL,
        stdout=stdout,
        stderr=subprocess.STDOUT if log_fd is not None else subprocess.DEVNULL,
        close_fds=True,
        pass_fds=(ready_w, go_r, exec_w),
    )
    os.close(ready_w)
    os.close(go_r)
    os.close(exec_w)
    ready_wait, _, _ = select.select([ready_r], [], [], 30.0)
    ready_bytes = os.read(ready_r, 6) if ready_wait else b""
    os.close(ready_r)
    if ready_bytes != b"READY\n" or process.poll() is not None:
        try:
            os.write(go_w, b"A")
        except OSError:
            pass
        os.close(go_w)
        os.close(exec_r)
        rc = process.wait(timeout=10)
        raise RuntimeError(f"armed child did not reach READY (bytes={ready_bytes!r}, exit={rc})")
    return {"process": process, "go_fd": go_w, "exec_error_fd": exec_r, "pid": process.pid, "ready_bytes": ready_bytes}


def abort_armed_child(handle: dict[str, Any]) -> int:
    try:
        os.write(handle["go_fd"], b"A")
    except OSError:
        # Closing the pipe is itself a fail-closed abort: the child sees EOF.
        pass
    finally:
        close_fd_quietly(handle.get("go_fd"))
        handle["go_fd"] = None
    process = handle["process"]
    exit_code = process.wait(timeout=15)
    close_fd_quietly(handle.get("exec_error_fd"))
    handle["exec_error_fd"] = None
    return exit_code


def wait_for_exec_status(handle: dict[str, Any], timeout: float = 20.0) -> tuple[bool, str | None]:
    fd = handle.get("exec_error_fd")
    if fd is None:
        return False, "exec-status-pipe-already-closed"
    ready, _, _ = select.select([fd], [], [], timeout)
    if not ready:
        return False, "exec-status-pipe-timeout"
    message = os.read(fd, 4096)
    close_fd_quietly(fd)
    handle["exec_error_fd"] = None
    if message:
        return False, message.decode("utf-8", errors="replace")
    return True, None


def rehearse_real_command() -> dict[str, Any]:
    source = verify_source_seal()
    helper = load_p174_helper()
    descriptor, descriptor_file, descriptor_sha = verify_descriptor(helper, source)
    if endpoint_root().exists() or endpoint_root().is_symlink() or (P175_ROOT / "claims").exists():
        raise RuntimeError("endpoint root/Protocol175 claim namespace exists before rehearsal")
    host_before = host_audit(require_endpoint_absent=True)
    target = rehearsal_path(source["source_commit_sha"])
    if target.exists() or target.is_symlink():
        raise RuntimeError("real-command rehearsal artifact already exists; preserve and stop")
    log_path = P175_ROOT / "preclaim" / f"armed_rehearsal_{source['source_commit_sha'][:12]}.log"
    if log_path.exists() or log_path.is_symlink():
        raise RuntimeError("armed rehearsal log already exists; preserve and stop")
    with log_path.open("xb", buffering=0) as log_stream:
        handle = spawn_armed_child(descriptor_file, descriptor, log_stream.fileno())
        child_pid = handle["pid"]
        child_alive_at_ready = handle["process"].poll() is None
        abort_exit = abort_armed_child(handle)
        os.fsync(log_stream.fileno())
    host_after = host_audit(require_endpoint_absent=True)
    if not child_alive_at_ready or abort_exit != 0:
        raise RuntimeError(f"real armed child READY/ABORT failed (alive={child_alive_at_ready}, exit={abort_exit})")
    if not endpoint_root_is_absent() or (P175_ROOT / "claims").exists():
        raise RuntimeError("real-command rehearsal created forbidden endpoint/claim state")
    report = {
        "schema": "TASK04_V5_ENDPOINT_REAL_COMMAND_ARMED_REHEARSAL_PROTOCOL175_V1",
        "status": "TASK04_V5_ENDPOINT_REAL_COMMAND_ARMED_REHEARSAL_PROTOCOL175_PASS",
        "source_commit_sha": source["source_commit_sha"],
        "source_seal_sha256": source["source_seal_sha256"],
        "launcher_sha256": source["files"]["launcher"],
        "armed_executor_sha256": source["files"]["armed_executor"],
        "recovery_wrapper_sha256": source["files"]["p174_wrapper"],
        "protocol174_launcher_sha256": source["files"]["p174_launcher"],
        "descriptor_path": str(descriptor_file),
        "descriptor_sha256": descriptor_sha,
        "executable": descriptor["executable"],
        "argv": descriptor["argv"],
        "cwd": descriptor["cwd"],
        "environment_metadata": descriptor["environment_metadata"],
        "environment_sha256": descriptor["environment_sha256"],
        "model_path": descriptor["model_path"],
        "endpoint_root": descriptor["endpoint_root"],
        "condition": CONDITION,
        "horizon_turns": 8,
        "canonical_trajectories": 40,
        "child_pid": child_pid,
        "child_ready_received": True,
        "child_alive_at_ready": child_alive_at_ready,
        "abort_sent": True,
        "child_exit_after_abort": abort_exit,
        "log_sha256": sha256_file(log_path),
        "official_claim_created": False,
        "go_sent": False,
        "evaluator_started": False,
        "endpoint_root_absent": True,
        "gpu_after_rehearsal": host_after["gpus"],
        "host_before": host_before,
        "host_after": host_after,
        "counters": {"model_calls": 0, "generation": 0, "optimizer_updates": 0, "critic_calls": 0, "teacher_forwards": 0, "evaluation_trajectories": 0},
    }
    report_sha = write_exclusive_json(target, report)
    return {"status": report["status"], "attestation_path": str(target), "attestation_sha256": report_sha, "descriptor_sha256": descriptor_sha, "host_after": host_after}


def endpoint_root_is_absent() -> bool:
    return not endpoint_root().exists() and not endpoint_root().is_symlink()


def expected_bindings(helper: Any, source: dict[str, Any], descriptor_sha: str, rehearsal_sha: str) -> dict[str, str]:
    inputs, _, history = verify_p174_history(helper)
    descriptor = read_json(descriptor_path(source["source_commit_sha"]))
    source_hashes = verify_source_files()
    return {
        **history,
        "protocol174_training_parquet_sha256": TRAIN_PARQUET_SHA256,
        "protocol174_task03_evaluator_sha256": TASK03_EVALUATOR_SHA256,
        "protocol174_endpoint_manifest_sha256": ENDPOINT_MANIFEST_SHA256,
        "protocol174_runtime_environment_contract_sha256": inputs["binding_hashes"]["runtime_environment_contract_sha256"],
        "protocol174_corrected_u10_inventory_sha256": U10_INVENTORY_SHA256,
        "protocol174_u10_inventory_digest_sha256": U10_INVENTORY_DIGEST_SHA256,
        "protocol174_compatibility_provenance_sha256": COMPATIBILITY_PROVENANCE_SHA256,
        "protocol175_protocol_sha256": source_hashes["protocol"],
        "protocol175_launcher_sha256": source_hashes["launcher"],
        "protocol175_armed_executor_sha256": source_hashes["armed_executor"],
        "protocol175_tests_sha256": source_hashes["tests"],
        "protocol175_source_seal_sha256": source["source_seal_sha256"],
        "protocol175_source_commit_sha256": source["source_commit_sha"],
        "protocol174_wrapper_sha256": source_hashes["p174_wrapper"],
        "protocol174_launcher_sha256": source_hashes["p174_launcher"],
        "execution_descriptor_sha256": descriptor_sha,
        "execution_descriptor_environment_sha256": descriptor["environment_sha256"],
        "real_command_armed_rehearsal_sha256": rehearsal_sha,
    }


def validate_auth(auth: dict[str, Any], helper: Any, source: dict[str, Any], descriptor_sha: str, rehearsal_sha: str) -> tuple[str, dict[str, Any]]:
    expected_status = "TASK04_V5_U10_ENDPOINT_RECOVERY_AUTHORIZED_PROTOCOL175"
    if auth.get("schema") != "TASK04_V5_U10_ENDPOINT_RECOVERY_AUTH_PROTOCOL175_V1" or auth.get("status") != expected_status or auth.get("protocol") != 175:
        raise RuntimeError("Protocol175 authorization identity mismatch")
    if auth.get("condition") != CONDITION or auth.get("scope") != "one_frozen_endpoint_evaluation_only":
        raise RuntimeError("Protocol175 authorization scope mismatch")
    if auth.get("repository") != "Back2p/RLSD-Terminal" or auth.get("source_commit_sha") != source["source_commit_sha"]:
        raise RuntimeError("Protocol175 authorization repository/source identity mismatch")
    flags = {
        "training": False, "resume": False, "retry_training": False,
        "lr_high": False, "blind": False, "terminal_bench": False,
    }
    if auth.get("forbidden_or_zero") != flags:
        raise RuntimeError("Protocol175 authorization widens forbidden scope")
    if auth.get("budget") != {"endpoint_evaluations": 1, "canonical_trajectories": 40, "task_count": 20, "slots_per_task": 2, "horizon_turns": 8}:
        raise RuntimeError("Protocol175 endpoint budget mismatch")
    paths = {
        "model": str(helper.COMPAT_POLICY),
        "source_u10_export": str(helper.SOURCE_EXPORT),
        "endpoint_root": str(helper.ENDPOINT_ROOT),
        "endpoint_manifest": str(helper.ENDPOINT_MANIFEST),
        "training_parquet": str(helper.TRAIN_PARQUET),
        "claim_namespace": str(P175_ROOT / "claims" / "AUTH_SHA_PREFIX"),
    }
    if auth.get("paths") != paths:
        raise RuntimeError("Protocol175 authorization path binding mismatch")
    host_snapshot = auth.get("host_snapshot")
    if not isinstance(host_snapshot, dict) or host_snapshot.get("host") != "lh4090-node031":
        raise RuntimeError("Protocol175 authorization host snapshot identity mismatch")
    zero = {"model_calls": 0, "generation": 0, "optimizer_updates": 0, "critic_calls": 0, "teacher_forwards": 0, "evaluation_trajectories": 0}
    if auth.get("counters_at_authorization") != zero:
        raise RuntimeError("Protocol175 authorization was not sealed before model/evaluation activity")
    expected = expected_bindings(helper, source, descriptor_sha, rehearsal_sha)
    if auth.get("binding_hashes") != expected:
        raise RuntimeError("Protocol175 authorization binding mismatch")
    if auth.get("source_commit_sha") != source["source_commit_sha"]:
        raise RuntimeError("Protocol175 authorization source commit mismatch")
    raw = (json.dumps(auth, sort_keys=True, indent=2, ensure_ascii=False) + "\n").encode("utf-8")
    raw_sha = sha256_bytes(raw)
    canonical = canonical_sha256(auth)
    return canonical, {"canonical_sha256": canonical, "raw_sha256": raw_sha}


def seal_auth_candidate() -> dict[str, Any]:
    source = verify_source_seal()
    helper = load_p174_helper()
    descriptor, descriptor_file, descriptor_sha = verify_descriptor(helper, source)
    rehearsal_file = rehearsal_path(source["source_commit_sha"])
    rehearsal = read_json(rehearsal_file)
    rehearsal_sha = sha256_file(rehearsal_file)
    if rehearsal.get("status") != "TASK04_V5_ENDPOINT_REAL_COMMAND_ARMED_REHEARSAL_PROTOCOL175_PASS":
        raise RuntimeError("real-command armed rehearsal did not pass")
    if rehearsal.get("descriptor_sha256") != descriptor_sha or rehearsal.get("official_claim_created") is not False or rehearsal.get("go_sent") is not False:
        raise RuntimeError("real-command rehearsal descriptor or no-GO contract mismatch")
    if rehearsal.get("evaluator_started") is not False or rehearsal.get("endpoint_root_absent") is not True:
        raise RuntimeError("real-command rehearsal did not remain model-free")
    zero = {"model_calls": 0, "generation": 0, "optimizer_updates": 0, "critic_calls": 0, "teacher_forwards": 0, "evaluation_trajectories": 0}
    if rehearsal.get("counters") != zero:
        raise RuntimeError("real-command rehearsal has nonzero model/evaluation counters")
    if (P175_ROOT / "claims").exists() or not endpoint_root_is_absent():
        raise RuntimeError("Protocol175 claim/output state exists before authorization")
    host = host_audit(require_endpoint_absent=True)
    bindings = expected_bindings(helper, source, descriptor_sha, rehearsal_sha)
    payload = {
        "schema": "TASK04_V5_U10_ENDPOINT_RECOVERY_AUTH_PROTOCOL175_V1",
        "status": "TASK04_V5_U10_ENDPOINT_RECOVERY_AUTHORIZED_PROTOCOL175",
        "protocol": 175,
        "repository": "Back2p/RLSD-Terminal",
        "source_commit_sha": source["source_commit_sha"],
        "condition": CONDITION,
        "scope": "one_frozen_endpoint_evaluation_only",
        "forbidden_or_zero": {"training": False, "resume": False, "retry_training": False, "lr_high": False, "blind": False, "terminal_bench": False},
        "budget": {"endpoint_evaluations": 1, "canonical_trajectories": 40, "task_count": 20, "slots_per_task": 2, "horizon_turns": 8},
        "paths": {
            "model": str(helper.COMPAT_POLICY),
            "source_u10_export": str(helper.SOURCE_EXPORT),
            "endpoint_root": str(helper.ENDPOINT_ROOT),
            "endpoint_manifest": str(helper.ENDPOINT_MANIFEST),
            "training_parquet": str(helper.TRAIN_PARQUET),
            "claim_namespace": str(P175_ROOT / "claims" / "AUTH_SHA_PREFIX"),
        },
        "binding_hashes": bindings,
        "host_snapshot": host,
        "counters_at_authorization": {"model_calls": 0, "generation": 0, "optimizer_updates": 0, "critic_calls": 0, "teacher_forwards": 0, "evaluation_trajectories": 0},
    }
    auth_path, digest_path = auth_candidate_paths(source["source_commit_sha"])
    if auth_path.exists() or digest_path.exists() or auth_path.is_symlink() or digest_path.is_symlink():
        raise RuntimeError("Protocol175 auth candidate path already exists; preserve and stop")
    if not auth_path.parent.exists():
        auth_path.parent.mkdir()
        fsync_directory(auth_path.parent.parent)
    auth_raw = (json.dumps(payload, sort_keys=True, indent=2, ensure_ascii=False) + "\n").encode("utf-8")
    canonical = canonical_sha256(payload)
    sidecar = {
        "schema": "TASK04_V5_U10_ENDPOINT_RECOVERY_AUTH_DIGEST_PROTOCOL175_V1",
        "status": "TASK04_V5_U10_ENDPOINT_RECOVERY_AUTH_DIGEST_PROTOCOL175",
        "path": auth_path.name,
        "raw_sha256": sha256_bytes(auth_raw),
        "canonical_sha256": canonical,
    }
    sidecar_raw = (json.dumps(sidecar, sort_keys=True, indent=2, ensure_ascii=False) + "\n").encode("utf-8")
    write_exclusive_bytes(auth_path, auth_raw)
    write_exclusive_bytes(digest_path, sidecar_raw)
    return {"status": payload["status"], "candidate_path": str(auth_path), "candidate_sha256": sha256_bytes(auth_raw), "canonical_sha256": canonical, "sidecar_sha256": sha256_bytes(sidecar_raw), "binding_hashes": bindings}


def verify_auth_files(source: dict[str, Any], helper: Any) -> tuple[dict[str, Any], Path, Path, str, str]:
    candidate_path, candidate_digest_path = auth_candidate_paths(source["source_commit_sha"])
    installed_path, installed_digest_path = auth_install_paths(source["source_commit_sha"])
    if not candidate_path.is_file() or candidate_path.is_symlink() or not candidate_digest_path.is_file() or candidate_digest_path.is_symlink():
        raise RuntimeError("reverse-verified Protocol175 candidate auth/digest is missing")
    if not installed_path.is_file() or installed_path.is_symlink() or not installed_digest_path.is_file() or installed_digest_path.is_symlink():
        raise RuntimeError("Protocol175 installed auth/digest is missing")
    raw = candidate_path.read_bytes()
    if installed_path.read_bytes() != raw or installed_digest_path.read_bytes() != candidate_digest_path.read_bytes():
        raise RuntimeError("installed Protocol175 auth bytes differ from reverse-verified candidate")
    candidate = json.loads(raw.decode("utf-8"))
    digest = read_json(candidate_digest_path)
    if digest.get("raw_sha256") != sha256_bytes(raw) or digest.get("canonical_sha256") != canonical_sha256(candidate):
        raise RuntimeError("Protocol175 auth digest sidecar mismatch")
    descriptor, descriptor_file, descriptor_sha = verify_descriptor(helper, source)
    rehearsal_file = rehearsal_path(source["source_commit_sha"])
    rehearsal_sha = sha256_file(rehearsal_file)
    canonical, _ = validate_auth(candidate, helper, source, descriptor_sha, rehearsal_sha)
    if canonical_sha256(candidate) != canonical:
        raise RuntimeError("Protocol175 authorization canonical SHA mismatch")
    return candidate, installed_path, installed_digest_path, sha256_bytes(raw), canonical


def install_auth() -> dict[str, Any]:
    source = verify_source_seal()
    helper = load_p174_helper()
    candidate_path, digest_path = auth_candidate_paths(source["source_commit_sha"])
    raw = candidate_path.read_bytes()
    auth = json.loads(raw.decode("utf-8"))
    sidecar = read_json(digest_path)
    descriptor, _, descriptor_sha = verify_descriptor(helper, source)
    rehearsal_sha = sha256_file(rehearsal_path(source["source_commit_sha"]))
    validate_auth(auth, helper, source, descriptor_sha, rehearsal_sha)
    if sidecar.get("raw_sha256") != sha256_bytes(raw) or sidecar.get("canonical_sha256") != canonical_sha256(auth):
        raise RuntimeError("GitHub-reverse-fetched Protocol175 auth candidate digest mismatch")
    installed_path, installed_digest_path = auth_install_paths(source["source_commit_sha"])
    if installed_path.exists() or installed_path.is_symlink() or installed_digest_path.exists() or installed_digest_path.is_symlink():
        raise RuntimeError("Protocol175 installed auth path already exists; preserve and stop")
    if not installed_path.parent.exists():
        installed_path.parent.mkdir()
        fsync_directory(installed_path.parent.parent)
    write_exclusive_bytes(installed_path, raw)
    write_exclusive_bytes(installed_digest_path, digest_path.read_bytes())
    return {"status": "TASK04_V5_U10_ENDPOINT_RECOVERY_AUTH_PROTOCOL175_INSTALLED_EXACT", "auth_path": str(installed_path), "auth_sha256": sha256_bytes(raw), "canonical_sha256": canonical_sha256(auth)}


def final_preclaim_audit(helper: Any, auth: dict[str, Any], *, allowed_pids: set[int] | None = None) -> dict[str, Any]:
    source = verify_source_seal()
    descriptor, _, descriptor_sha = verify_descriptor(helper, source)
    rehearsal_sha = sha256_file(rehearsal_path(source["source_commit_sha"]))
    validate_auth(auth, helper, source, descriptor_sha, rehearsal_sha)
    if not endpoint_root_is_absent():
        raise RuntimeError("frozen endpoint output root exists before Protocol175 claim")
    claims = P175_ROOT / "claims"
    if claims.exists():
        existing = sorted(str(path) for path in claims.rglob("ENDPOINT_EVAL_CLAIM_PROTOCOL175.json"))
        if existing:
            raise RuntimeError(f"Protocol175 claim already exists; no retry: {existing}")
    return host_audit(allowed_pids=allowed_pids, require_endpoint_absent=True)


def create_claim_and_go(claim_path: Path, payload: dict[str, Any], go_fd: int) -> Path:
    claim_raw = (json.dumps(payload, sort_keys=True, indent=2, ensure_ascii=False) + "\n").encode("utf-8")
    claim_path = atomic_create_claim(claim_path, claim_raw)
    os.write(go_fd, b"G")
    return claim_path


def close_fd_quietly(fd: int | None) -> None:
    if fd is None:
        return
    try:
        os.close(fd)
    except OSError:
        pass


def post_claim_wait(handle: dict[str, Any], *, go_sent: bool) -> tuple[bool, str | None, int]:
    """After a durable claim, never retry: drain the one child into a terminal state."""
    close_fd_quietly(handle.get("go_fd"))
    if not go_sent:
        # EOF makes the READY child exit without evaluating.
        try:
            handle["process"].wait(timeout=15)
        except subprocess.TimeoutExpired:
            observed = handle["process"].poll()
            close_fd_quietly(handle.get("exec_error_fd"))
            handle["exec_error_fd"] = None
            return False, "GO was not sent; armed child did not exit after pipe close", 124 if observed is None else int(observed)
        close_fd_quietly(handle.get("exec_error_fd"))
        handle["exec_error_fd"] = None
        return False, "GO was not sent after claim creation", int(handle["process"].returncode or 0)
    exec_ok = False
    exec_error: str | None = None
    try:
        exec_ok, exec_error = wait_for_exec_status(handle)
    except BaseException as exc:
        exec_error = f"exec-status collection failed: {type(exc).__name__}: {exc}"
    # The GO byte has already been delivered. Wait for this exact evaluator child;
    # never replace, resume, or spawn another process.
    try:
        exit_code = handle["process"].wait()
    except BaseException as exc:
        exec_error = (exec_error + "; " if exec_error else "") + f"child wait failed: {type(exc).__name__}: {exc}"
        exit_code = handle["process"].poll()
        if exit_code is None:
            exit_code = 124
    return exec_ok, exec_error, int(exit_code)


def atomic_create_claim(claim_path: Path, raw: bytes) -> Path:
    root = claim_path.parent
    claims_dir = root.parent
    if not claims_dir.is_dir() or not root.is_dir() or claims_dir.is_symlink() or root.is_symlink():
        raise RuntimeError("Protocol175 claim parent directories were not precreated safely")
    flags = os.O_WRONLY | os.O_CREAT | os.O_EXCL
    if hasattr(os, "O_NOFOLLOW"):
        flags |= os.O_NOFOLLOW
    fd = os.open(claim_path, flags, 0o444)
    try:
        with os.fdopen(fd, "wb", closefd=False) as stream:
            stream.write(raw)
            stream.flush()
            os.fsync(stream.fileno())
    finally:
        os.close(fd)
    fsync_directory(root)
    return claim_path


def dispatch() -> int:
    source = verify_source_seal()
    helper = load_p174_helper()
    descriptor, descriptor_file, descriptor_sha = verify_descriptor(helper, source)
    auth, installed_path, _, auth_raw_sha, auth_canonical_sha = verify_auth_files(source, helper)
    auth_prefix = auth_canonical_sha[:16]
    claim_path, result_path = claim_paths(auth_canonical_sha)
    ready_path = P175_ROOT / "ready_to_evaluate" / f"READY_TO_EVALUATE_PROTOCOL175_{auth_prefix}.json"
    log_path = P175_ROOT / "logs" / f"endpoint_eval_dispatch_protocol175_{auth_prefix}.log"
    if ready_path.exists() or ready_path.is_symlink() or log_path.exists() or log_path.is_symlink():
        raise RuntimeError("Protocol175 READY/log path already exists; preserve and stop")
    if claim_path.exists() or claim_path.is_symlink() or result_path.exists() or result_path.is_symlink():
        raise RuntimeError("Protocol175 claim/result path already exists; no retry")
    rehearsal_sha = sha256_file(rehearsal_path(source["source_commit_sha"]))
    host_before = final_preclaim_audit(helper, auth)

    # Prepare every path and fd before spawning the armed child or creating the claim.
    claims_dir = claim_path.parent.parent
    claim_root = claim_path.parent
    if not claims_dir.exists():
        claims_dir.mkdir()
        fsync_directory(P175_ROOT)
    if not claim_root.exists():
        claim_root.mkdir()
        fsync_directory(claims_dir)
    if claim_root.is_symlink() or claims_dir.is_symlink():
        raise RuntimeError("Protocol175 claim directories must not be symlinks")
    if claim_path.exists():
        raise RuntimeError("Protocol175 claim appeared before dispatch")

    with log_path.open("xb", buffering=0) as log_stream:
        fsync_directory(log_path.parent)
        handle = spawn_armed_child(descriptor_file, descriptor, log_stream.fileno())
        pid = handle["pid"]
        claim_created = False
        go_sent = False
        ready_sha: str | None = None
        host_ready: dict[str, Any] | None = None
        dispatch_error: str | None = None
        exec_ok = False
        exec_error: str | None = None
        exit_code = 124
        try:
            ready_path_payload = {
                "schema": "TASK04_V5_U10_READY_TO_EVALUATE_PROTOCOL175_V1",
                "status": "READY_TO_EVALUATE_PROTOCOL175",
                "source_commit_sha": source["source_commit_sha"],
                "launcher_sha256": source["files"]["launcher"],
                "armed_executor_sha256": source["files"]["armed_executor"],
                "recovery_wrapper_sha256": source["files"]["p174_wrapper"],
                "protocol174_launcher_sha256": source["files"]["p174_launcher"],
                "task03_evaluator_sha256": TASK03_EVALUATOR_SHA256,
                "endpoint_manifest_sha256": ENDPOINT_MANIFEST_SHA256,
                "training_parquet_sha256": TRAIN_PARQUET_SHA256,
                "compatibility_provenance_sha256": COMPATIBILITY_PROVENANCE_SHA256,
                "u10_corrected_inventory_sha256": U10_INVENTORY_SHA256,
                "u10_corrected_inventory_digest_sha256": U10_INVENTORY_DIGEST_SHA256,
                "protocol174_claim_sha256": P174_CLAIM_SHA256,
                "descriptor_path": str(descriptor_file),
                "descriptor_sha256": descriptor_sha,
                "executable": descriptor["executable"],
                "argv": descriptor["argv"],
                "cwd": descriptor["cwd"],
                "environment_metadata": descriptor["environment_metadata"],
                "environment_sha256": descriptor["environment_sha256"],
                "model_path": descriptor["model_path"],
                "endpoint_root": descriptor["endpoint_root"],
                "condition": CONDITION,
                "horizon_turns": 8,
                "canonical_trajectories": 40,
                "task_keys_sha256": ENDPOINT_MANIFEST_SHA256,
                "child_pid": pid,
                "child_ready_timestamp_utc": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
                "child_alive_at_ready": handle["process"].poll() is None,
                "model_calls": 0,
                "endpoint_trajectories": 0,
            }
            if not ready_path_payload["child_alive_at_ready"]:
                raise RuntimeError("armed child exited before READY attestation")
            ready_sha = write_exclusive_json(ready_path, ready_path_payload)
            host_ready = final_preclaim_audit(helper, auth, allowed_pids={pid})
            if handle["process"].poll() is not None:
                raise RuntimeError("armed child exited after READY attestation but before claim")
            if not endpoint_root_is_absent() or claim_path.exists():
                raise RuntimeError("endpoint/claim appeared at final preclaim boundary")

            claim_payload = {
                "schema": "TASK04_V5_U10_ENDPOINT_EVAL_CLAIM_PROTOCOL175_V1",
                "status": "ENDPOINT_EVAL_CLAIM_PROTOCOL175",
                "protocol": 175,
                "claimed_at_utc": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
                "authorization_raw_sha256": auth_raw_sha,
                "authorization_canonical_sha256": auth_canonical_sha,
                "authorization_path": str(installed_path),
                "ready_attestation_path": str(ready_path),
                "ready_attestation_sha256": ready_sha,
                "execution_descriptor_sha256": descriptor_sha,
                "real_command_armed_rehearsal_sha256": rehearsal_sha,
                "condition": CONDITION,
                "endpoint_manifest_sha256": ENDPOINT_MANIFEST_SHA256,
                "model_path": descriptor["model_path"],
                "endpoint_root": descriptor["endpoint_root"],
                "trajectory_budget": 40,
                "horizon_turns": 8,
                "armed_child_pid": pid,
                "host_before": host_before,
                "host_ready": host_ready,
                "counters_before_eval": {"model_calls": 0, "generation": 0, "optimizer_updates": 0, "critic_calls": 0, "teacher_forwards": 0, "endpoint_trajectories": 0},
            }
            claim_path = create_claim_and_go(claim_path, claim_payload, handle["go_fd"])
            claim_created = True
            go_sent = True
            close_fd_quietly(handle["go_fd"])
            handle["go_fd"] = None
            exec_ok, exec_error, exit_code = post_claim_wait(handle, go_sent=go_sent)
        except BaseException as exc:
            claim_created = claim_created or claim_path.exists()
            if not claim_created:
                try:
                    abort_armed_child(handle)
                except BaseException:
                    pass
                raise
            dispatch_error = f"{type(exc).__name__}: {exc}"
            exec_ok, exec_error, exit_code = post_claim_wait(handle, go_sent=go_sent)
        finally:
            try:
                os.fsync(log_stream.fileno())
            except OSError:
                pass

    if not claim_created:
        raise RuntimeError("Protocol175 ended before a claim was created; preserve preclaim evidence and stop")

    return finalize_after_claim(
        helper=helper,
        source=source,
        descriptor=descriptor,
        descriptor_sha=descriptor_sha,
        auth=auth,
        auth_raw_sha=auth_raw_sha,
        auth_canonical_sha=auth_canonical_sha,
        claim_path=claim_path,
        result_path=result_path,
        ready_path=ready_path,
        log_path=log_path,
        ready_sha=ready_sha,
        pid=pid,
        exec_ok=exec_ok,
        exec_error=exec_error,
        exit_code=exit_code,
        host_ready=host_ready,
        dispatch_error=dispatch_error,
    )


def count_jsonl_rows(path: Path) -> int:
    if not path.is_file() or path.is_symlink():
        return 0
    with path.open("r", encoding="utf-8") as stream:
        return sum(1 for line in stream if line.strip())


def finalize_after_claim(**kwargs: Any) -> int:
    helper = kwargs["helper"]
    claim_path = kwargs["claim_path"]
    result_path = kwargs["result_path"]
    endpoint = helper.ENDPOINT_ROOT
    summary_path = endpoint / "summary.json"
    trajectories_path = endpoint / "trajectories.jsonl"
    summary = read_json(summary_path) if summary_path.is_file() and not summary_path.is_symlink() else None
    validation = None
    validation_error = None
    if isinstance(summary, dict) and trajectories_path.is_file() and not trajectories_path.is_symlink():
        try:
            manifest = json.loads(helper.ENDPOINT_MANIFEST.read_text(encoding="utf-8"))
            validation = helper.verify_endpoint_result(summary, trajectories_path, manifest)
        except Exception as exc:
            validation_error = f"{type(exc).__name__}: {exc}"
    else:
        validation_error = "summary or canonical trajectory file missing"
    try:
        host_after = host_audit(require_endpoint_absent=False)
        host_after_error = None
    except Exception as exc:
        host_after = None
        host_after_error = f"{type(exc).__name__}: {exc}"
    success = (
        kwargs["exec_ok"] is True
        and kwargs["exit_code"] == 0
        and validation is not None
        and validation_error is None
        and kwargs["exec_error"] is None
        and kwargs.get("dispatch_error") is None
    )
    rows = count_jsonl_rows(trajectories_path)
    result = {
        "schema": "TASK04_V5_U10_ENDPOINT_RESULT_PROTOCOL175_V1",
        "status": "TASK04_V5_U10_ENDPOINT_SUCCESS_PROTOCOL175" if success else "TASK04_V5_U10_ENDPOINT_FAIL_CLOSED_PROTOCOL175",
        "protocol": 175,
        "source_commit_sha": kwargs["source"]["source_commit_sha"],
        "authorization_raw_sha256": kwargs["auth_raw_sha"],
        "authorization_canonical_sha256": kwargs["auth_canonical_sha"],
        "claim_path": str(claim_path),
        "claim_sha256": sha256_file(claim_path),
        "ready_attestation_path": str(kwargs["ready_path"]),
        "ready_attestation_sha256": kwargs["ready_sha"],
        "execution_descriptor_sha256": kwargs["descriptor_sha"],
        "armed_child_pid": kwargs["pid"],
        "evaluator_exec_succeeded": kwargs["exec_ok"],
        "evaluator_exec_error": kwargs["exec_error"],
        "dispatch_error": kwargs.get("dispatch_error"),
        "evaluator_exit_code": kwargs["exit_code"],
        "evaluator_started": kwargs["exec_ok"] is True,
        "dispatch_log_path": str(kwargs["log_path"]),
        "dispatch_log_sha256": sha256_file(kwargs["log_path"]),
        "endpoint_root": str(endpoint),
        "endpoint_root_exists": endpoint.exists(),
        "summary_path": str(summary_path),
        "summary_sha256": sha256_file(summary_path) if summary_path.is_file() and not summary_path.is_symlink() else None,
        "trajectories_path": str(trajectories_path),
        "trajectories_sha256": sha256_file(trajectories_path) if trajectories_path.is_file() and not trajectories_path.is_symlink() else None,
        "canonical_trajectory_rows_observed": rows,
        "summary": summary,
        "canonical_validation": validation,
        "canonical_validation_error": validation_error,
        "host_ready": kwargs["host_ready"],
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
        "model_calls": summary.get("model_calls") if isinstance(summary, dict) else None,
    }
    write_exclusive_json(result_path, result)
    return 0 if success else 1


def install_auth_command() -> dict[str, Any]:
    return install_auth()


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser()
    modes = parser.add_mutually_exclusive_group(required=True)
    modes.add_argument("--seal-descriptor", action="store_true")
    modes.add_argument("--rehearse", action="store_true")
    modes.add_argument("--seal-auth-candidate", action="store_true")
    modes.add_argument("--install-auth", action="store_true")
    modes.add_argument("--dispatch", action="store_true")
    args = parser.parse_args(argv)
    try:
        if args.seal_descriptor:
            report = seal_descriptor()
            print(json.dumps(report, sort_keys=True, indent=2), flush=True)
            return 0
        if args.rehearse:
            report = rehearse_real_command()
            print(json.dumps(report, sort_keys=True, indent=2), flush=True)
            return 0
        if args.seal_auth_candidate:
            report = seal_auth_candidate()
            print(json.dumps(report, sort_keys=True, indent=2), flush=True)
            return 0
        if args.install_auth:
            report = install_auth_command()
            print(json.dumps(report, sort_keys=True, indent=2), flush=True)
            return 0
        return dispatch()
    except Exception as exc:
        print(f"TASK04_V5_U10_ENDPOINT_RECOVERY_PROTOCOL175_BLOCKED: {type(exc).__name__}: {exc}", file=sys.stderr, flush=True)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
