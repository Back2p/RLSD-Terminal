#!/usr/bin/env python3
"""Protocol198 model-free evidence gates A-C and artifact helpers.

All production checks fail closed and use fresh, exclusive evidence paths. This
module never imports Torch/Ray/Transformers/vLLM and never consumes a model-call
authorization. Gate D is delegated to the exact shared pre-model helper in the
Protocol197 executor, which the training dispatch also invokes.
"""

from __future__ import annotations

import difflib
import hashlib
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import time
from typing import Any


REPO_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO_ROOT / "scripts"))
sys.path.insert(0, str(REPO_ROOT / "src"))
import r3_protocol198_binding as binding
import r3_protocol197_executor as executor

sys.path.remove(str(REPO_ROOT / "src"))
sys.path.remove(str(REPO_ROOT / "scripts"))


P198_ROOT = REPO_ROOT / binding.P198_ROOT
P198_QUAL = P198_ROOT / "qualification/requalification_v2"
P198_INVENTORY = P198_QUAL / "original_gate_e_file_inventory.json"
P198_TEST_ATTESTATION = P198_QUAL / "model_free_suite_attestation.json"
P198_TEST_LOG = P198_QUAL / "model_free_suite_output.txt"
P198_SOURCE_QUAL = P198_QUAL / "source_qualification.json"
P198_SOURCE_DELTA = P198_QUAL / "source_delta_audit.json"
P198_CARRY = P198_QUAL / "carry_forward_certificate.json"

ZERO_ACTIVITY = {
    "model_weight_loads": 0,
    "model_forwards": 0,
    "generation_requests": 0,
    "optimizer_constructions": 0,
    "optimizer_updates": 0,
    "critic_calls": 0,
    "teacher_forwards": 0,
    "endpoint_trajectories": 0,
}

EXPECTED_EXECUTOR_CHANGED_FUNCTIONS = {
    "create_github_reverse_verification", "expected_execution_binding_payload",
    "expected_training_authorization_payload", "seal_training_authorization",
    "training_preflight", "dispatch", "validate_binding_and_authorization",
    "validate_github_reverse_verification", "verified_gate_e_inputs",
    "verify_source_commit_files", "verify_source_qualification",
}
EXPECTED_EXECUTOR_ADDED_FUNCTIONS = {
    "repo_relative_regular_file", "verify_protocol198_source_qualification",
    "protocol198_recovery_binding", "protocol198_training_dispatch_spec",
    "protocol198_dispatch_spec_evidence", "protocol198_require_gate_d_dispatch_spec_match",
    "protocol198_pre_model_helper", "protocol198_gate_d_preflight",
    "verify_protocol198_gate_d_preflight",
}
EXPECTED_TRAINER_CHANGED_FUNCTIONS = {"load_protocol197_execution_binding"}
EXPECTED_TRAINER_ADDED_FUNCTIONS = {
    "protocol198_source_hashes", "protocol198_source_paths",
    "validate_protocol198_recovery_binding",
}


def sha256_bytes(raw: bytes) -> str:
    return hashlib.sha256(raw).hexdigest()


def sha256_file(path: Path) -> str:
    return binding.sha256_file(path)


def write_new_json(path: Path, value: dict[str, Any]) -> None:
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o644)
    with os.fdopen(fd, "w", encoding="utf-8") as handle:
        json.dump(value, handle, sort_keys=True, indent=2, ensure_ascii=False)
        handle.write("\n")
        handle.flush()
        os.fsync(handle.fileno())
    dir_fd = os.open(path.parent, os.O_RDONLY)
    try:
        os.fsync(dir_fd)
    finally:
        os.close(dir_fd)


def write_new_bytes(path: Path, raw: bytes) -> None:
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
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


def require_status(record: dict[str, Any], status: str, protocol: str = "Protocol198") -> None:
    if record.get("status") != status or record.get("protocol") != protocol:
        raise RuntimeError(f"Protocol198 expected {protocol}/{status}; observed {record.get('protocol')}/{record.get('status')}")


def require_zero_activity(record: dict[str, Any]) -> None:
    for key, expected in ZERO_ACTIVITY.items():
        if record.get(key) != expected:
            raise RuntimeError(f"Protocol198 model-free gate has nonzero/unknown {key}: {record.get(key)!r}")


def verify_review_authority() -> tuple[dict[str, Any], dict[str, Any]]:
    review = executor.read_json(binding.P198_REVIEW_AUTHORIZATION)
    audit = executor.read_json(binding.P198_REVIEW_AUDIT)
    if (
        review.get("status") != "R3_PROTOCOL198_ENGINEERING_REPAIR_AND_CONDITIONAL_CONTINUATION_AUTHORIZED"
        or review.get("protocol") != "Protocol198"
        or review.get("is_executable_model_call_token") is not False
        or review.get("model_dispatch_enabled_by_this_file") is not False
        or review.get("binding_hashes", {}).get("protocol_sha256") != sha256_file(executor.P198_PROTOCOL_DOC)
        or review.get("binding_hashes", {}).get("review_audit_sha256") != sha256_file(executor.P198_REVIEW_AUDIT)
        or audit.get("status") != "R3_PROTOCOL198_READ_ONLY_REVIEW_COMPLETED"
        or audit.get("host") != executor.EXPECTED_HOST
        or audit.get("gate_e_attestation_sha256") != binding.P197_GATE_E_FINAL_SHA256
        or audit.get("gate_e_ready_sha256") != binding.P197_GATE_E_READY_SHA256
        or audit.get("gate_e_claim_sha256") != binding.P197_GATE_E_CLAIM_SHA256
        or audit.get("source_qualification_v3_sha256") != binding.P197_SOURCE_QUALIFICATION_SHA256
        or audit.get("gate_e_child_return_code") != 0
        or any(audit.get(key) != 0 for key in (
            "historical_target_model_forwards", "historical_generation_requests",
            "historical_optimizer_updates", "historical_critic_calls",
            "historical_teacher_forwards", "historical_endpoint_trajectories",
            "review_added_model_activity",
        ))
        or audit.get("training_and_endpoint_roots_absent") is not True
    ):
        raise RuntimeError("Protocol198 review authorization/audit does not match immutable Gate E anchors")
    return review, audit


def gate_a_original_evidence_inventory() -> dict[str, Any]:
    """Compare the live server event, repo mirror, and original sealed hashes."""
    executor.require_model_free_imports()
    executor.require_absent(P198_INVENTORY)
    review, review_audit = verify_review_authority()
    p197_qual = executor.read_json(executor.SOURCE_QUALIFICATION)
    gate_e = executor.read_json(executor.GATE_E_FINAL_ATTESTATION)
    if (
        sha256_file(executor.SOURCE_QUALIFICATION) != binding.P197_SOURCE_QUALIFICATION_SHA256
        or p197_qual.get("source_commit") != binding.P197_SOURCE_COMMIT
        or p197_qual.get("status") != "R3_PROTOCOL197_GATES_A_D_SOURCE_QUALIFICATION_PASS"
        or sha256_file(executor.GATE_E_FINAL_ATTESTATION) != binding.P197_GATE_E_FINAL_SHA256
        or sha256_file(executor.GATE_E_READY_MIRROR) != binding.P197_GATE_E_READY_SHA256
        or executor.GATE_E_READY_ATTESTATION.is_symlink()
        or not executor.GATE_E_READY_ATTESTATION.is_file()
        or executor.GATE_E_READY_ATTESTATION.read_bytes() != executor.GATE_E_READY_MIRROR.read_bytes()
        or gate_e.get("status") != "R3_PROTOCOL197_GATE_E_LOAD_ONLY_FSDP_MEMORY_PASS"
        or gate_e.get("source_qualification_sha256") != binding.P197_SOURCE_QUALIFICATION_SHA256
        or gate_e.get("ready_attestation_sha256") != binding.P197_GATE_E_READY_SHA256
        or gate_e.get("gate_e_claim_sha256") != binding.P197_GATE_E_CLAIM_SHA256
        or gate_e.get("model_weight_loads") != 8
        or gate_e.get("rank_summary", {}).get("rank_count") != 8
        or gate_e.get("rank_summary", {}).get("minimum_device_free_after_wrap_bytes", 0) < executor.GATE_E_MIN_FREE_BYTES
        or gate_e.get("gate_e_child_exit_sha256") != sha256_file(
            executor.P197_GATE_E_LIFECYCLE_MIRROR_ROOT / binding.P198_LIFECYCLE_NAMES[0]
        )
        or any(gate_e.get(key) != 0 for key in (
            "model_forwards", "generation_requests", "optimizer_constructions",
            "optimizer_updates", "critic_calls", "teacher_forwards", "endpoint_trajectories",
        ))
        or gate_e.get("training_run_root_absent") is not True
        or gate_e.get("endpoint_run_root_absent") is not True
        or gate_e.get("protocol197_training_authorization_absent") is not True
        or gate_e.get("protocol197_execution_binding_absent") is not True
    ):
        raise RuntimeError("Protocol198 Gate A immutable P197/Gate E evidence changed or failed its original contract")

    mirror_hashes = binding.gate_e_lifecycle_inventory(REPO_ROOT)
    runtime_hashes: dict[str, str] = {}
    for relative in binding.P198_GATE_E_PATHS[:17]:
        mirror_path = binding.regular_file(REPO_ROOT, relative)
        runtime_path = executor.GATE_E_ROOT / relative.relative_to(binding.P197_GATE_E_LIFECYCLE_ROOT)
        if runtime_path.is_symlink() or not runtime_path.is_file():
            raise RuntimeError(f"Protocol198 live Gate E lifecycle file missing/unsafe: {runtime_path}")
        if runtime_path.read_bytes() != mirror_path.read_bytes():
            raise RuntimeError(f"Protocol198 live Gate E bytes differ from Git mirror: {relative}")
        runtime_hashes[relative.as_posix()] = sha256_file(runtime_path)
    if runtime_hashes != mirror_hashes or len(runtime_hashes) != 17:
        raise RuntimeError("Protocol198 live-to-mirror Gate E inventory mismatch")

    child_exit = executor.read_json(executor.GATE_E_ROOT / binding.P198_LIFECYCLE_NAMES[0])
    if child_exit.get("status") != "R3_JOB_CHILD_EXITED" or child_exit.get("return_code") != 0:
        raise RuntimeError("Protocol198 original Gate E child did not exit successfully")
    review_hash = sha256_file(executor.P198_REVIEW_AUTHORIZATION)
    review_audit_hash = sha256_file(executor.P198_REVIEW_AUDIT)
    inventory = {
        "status": "R3_PROTOCOL198_ORIGINAL_GATE_E_INVENTORY_VERIFIED",
        "protocol": "Protocol198",
        "host": executor.EXPECTED_HOST,
        "runtime_root": str(executor.GATE_E_ROOT),
        "repository_mirror_root": str(executor.P197_GATE_E_LIFECYCLE_MIRROR_ROOT),
        "file_paths": list(mirror_hashes),
        "file_sha256": mirror_hashes,
        "file_count": len(mirror_hashes),
        "runtime_file_sha256": runtime_hashes,
        "ready_runtime_path": str(executor.GATE_E_READY_ATTESTATION),
        "ready_mirror_path": str(executor.GATE_E_READY_MIRROR),
        "ready_runtime_sha256": sha256_file(executor.GATE_E_READY_ATTESTATION),
        "ready_mirror_sha256": sha256_file(executor.GATE_E_READY_MIRROR),
        "gate_e_final_attestation_sha256": sha256_file(executor.GATE_E_FINAL_ATTESTATION),
        "p197_source_qualification_sha256": sha256_file(executor.SOURCE_QUALIFICATION),
        "review_authorization_sha256": review_hash,
        "review_audit_sha256": review_audit_hash,
        "review_protocol_sha256": review["binding_hashes"]["protocol_sha256"],
        "review_audit": review_audit,
        "gate_e_child_return_code": 0,
        "historical_model_weight_loads": 8,
        "historical_model_forwards": 0,
        "historical_generation_requests": 0,
        "historical_optimizer_updates": 0,
        "historical_critic_calls": 0,
        "historical_teacher_forwards": 0,
        "historical_endpoint_trajectories": 0,
        "p198_model_activity": dict(ZERO_ACTIVITY),
        "comparison": "17 raw lifecycle/rank files and READY runtime bytes exactly match their sealed repo mirrors",
    }
    write_new_json(P198_INVENTORY, inventory)
    return inventory


def _run(command: list[str], env: dict[str, str], *, timeout: int) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        command, cwd=REPO_ROOT, env=env, capture_output=True,
        text=True, timeout=timeout, check=False,
    )


def run_model_free_suite() -> dict[str, Any]:
    """Run pinned suite, compile, tmux self-test and real harmless torchrun probe."""
    executor.require_model_free_imports()
    executor.require_absent(P198_TEST_ATTESTATION, P198_TEST_LOG)
    py = executor.PYTHON
    source_paths = executor.P198_SOURCE_PATHS
    compile_paths = sorted({path for path in source_paths.values() if path.endswith(".py")})
    env = executor.safe_job_environment()
    env["CUDA_VISIBLE_DEVICES"] = ""
    env["PYTHONDONTWRITEBYTECODE"] = "1"
    compile_command = [py, "-m", "py_compile", *[str(REPO_ROOT / path) for path in compile_paths]]
    compile_result = _run(compile_command, env, timeout=300)
    test_command = [py, "-m", "unittest", "discover", "-s", "tests", "-p", "test_r3_protocol*.py", "-v"]
    test_result = _run(test_command, env, timeout=3600)
    test_count = skipped = None
    summary_error = None if compile_result.returncode == 0 else "Protocol198 pinned py_compile failed"
    if compile_result.returncode == 0:
        try:
            test_count, skipped = executor.parse_unittest_summary(
                test_result.stdout + test_result.stderr, test_result.returncode
            )
            if skipped != 0:
                raise RuntimeError(f"Protocol198 requires zero skipped tests, got {skipped}")
        except RuntimeError as exc:
            summary_error = str(exc)

    supervisor_command = [py, str(executor.SUPERVISOR_PATH), "self-test"]
    supervisor_result = _run(supervisor_command, env, timeout=180) if summary_error is None else None
    supervisor_record = None
    if supervisor_result and supervisor_result.returncode == 0:
        try:
            supervisor_record = json.loads(supervisor_result.stdout)
            executor.validate_supervisor_selftest_result(supervisor_record)
        except (json.JSONDecodeError, RuntimeError) as exc:
            summary_error = f"Protocol198 tmux supervisor self-test invalid: {exc}"
    else:
        summary_error = summary_error or "Protocol198 tmux supervisor self-test failed"

    probe_output_root = Path("/tmp") / f"r3-p197-env-audit-{os.getpid()}-{time.time_ns()}"
    probe_command = [
        py,
        str(REPO_ROOT / source_paths["torchrun_environment_probe"]),
        "--repo", str(REPO_ROOT), "--output-root", str(probe_output_root),
    ]
    probe_result = _run(probe_command, env, timeout=1200) if summary_error is None else None
    probe_audit = None
    probe_hashes: dict[str, str] = {}
    if probe_result and probe_result.returncode == 0:
        audit_path = probe_output_root / "audit.json"
        if audit_path.is_file() and not audit_path.is_symlink():
            probe_audit = json.loads(audit_path.read_text(encoding="utf-8"))
            for path in sorted(probe_output_root.rglob("*")):
                if path.is_file() and not path.is_symlink():
                    probe_hashes[str(path.relative_to(probe_output_root))] = sha256_file(path)
        if (
            not isinstance(probe_audit, dict)
            or probe_audit.get("status") != "PROTOCOL197_TORCHRUN_ENVIRONMENT_REGRESSION_PASS"
            or probe_audit.get("production_qualification") is not False
            or [item.get("case") for item in probe_audit.get("cases", [])] != list(executor.GATE_D_TORCHRUN_PROBE_CASES)
            or any(probe_audit.get(key) != 0 for key in (
                "model_weight_loads", "model_forwards", "generation_requests",
                "optimizer_updates", "teacher_forwards", "critic_calls", "endpoint_trajectories",
            ))
        ):
            summary_error = "Protocol198 actual torchrun environment regression failed its exact contract"
    else:
        summary_error = summary_error or "Protocol198 actual torchrun environment regression process failed"

    output = (
        "=== PINNED PY_COMPILE ===\n" + compile_result.stdout + compile_result.stderr
        + f"\ncompile_return_code={compile_result.returncode}\n"
        + "\n=== PINNED FULL MODEL-FREE UNITTEST SUITE ===\n"
        + test_result.stdout + test_result.stderr
        + f"\ntest_return_code={test_result.returncode}\n"
        + "\n=== TMUX SUPERVISOR SELF-TEST ===\n"
        + ((supervisor_result.stdout + supervisor_result.stderr) if supervisor_result else "NOT_RUN\n")
        + "\n=== REAL PINNED TORCHRUN ENVIRONMENT PROBE ===\n"
        + ((probe_result.stdout + probe_result.stderr) if probe_result else "NOT_RUN\n")
        + (json.dumps(probe_audit, sort_keys=True, indent=2) + "\n" if probe_audit else "")
    )
    if summary_error is None and compile_result.returncode == 0 and test_result.returncode == 0 and test_count is not None:
        trainer, _, _ = executor.import_runtime_modules()
        executor.require_model_free_imports()
        source_hashes = trainer.protocol198_source_hashes()
        if source_hashes != {
            role: sha256_file(REPO_ROOT / rel) for role, rel in trainer.protocol198_source_paths().items()
        }:
            raise RuntimeError("Protocol198 source bytes changed while the model-free suite ran")
        log_bytes = output.encode("utf-8")
        write_new_bytes(P198_TEST_LOG, log_bytes)
        attestation = {
            "status": "R3_PROTOCOL198_MODEL_FREE_SUITE_PASS",
            "protocol": "Protocol198",
            "source_commit": subprocess.run(
                ["git", "rev-parse", "HEAD"], cwd=REPO_ROOT, check=True,
                capture_output=True, text=True,
            ).stdout.strip(),
            "source_paths": trainer.protocol198_source_paths(),
            "source_bindings": source_hashes,
            "runtime_identity": trainer.runtime_identity(),
            "compile_command": compile_command,
            "compile_paths": compile_paths,
            "compile_return_code": compile_result.returncode,
            "test_command": test_command,
            "test_count": test_count,
            "passed_count": test_count,
            "skipped_count": 0,
            "failed_count": 0,
            "test_return_code": test_result.returncode,
            "supervisor_command": supervisor_command,
            "supervisor_cases": supervisor_record["cases"],
            "torchrun_probe_command": probe_command,
            "torchrun_probe_status": probe_audit["status"],
            "torchrun_probe_cases": [
                {"case": row["case"], "rank_count": row["rank_count"], "observed": row["observed"]}
                for row in probe_audit["cases"]
            ],
            "torchrun_probe_file_sha256": probe_hashes,
            "test_output_sha256": sha256_bytes(log_bytes),
            "test_output_path": str(P198_TEST_LOG.relative_to(REPO_ROOT)),
            "probe_output_root": str(probe_output_root),
            **ZERO_ACTIVITY,
        }
        write_new_json(P198_TEST_ATTESTATION, attestation)
        return attestation

    # Keep failed pre-claim attempts in fresh /tmp files; never overwrite sealed evidence.
    failure_path = Path("/tmp") / f"r3-protocol198-model-free-failure-{time.time_ns()}.txt"
    failure_path.write_text(output + f"\nFailure: {summary_error}\n", encoding="utf-8")
    raise RuntimeError(f"Protocol198 model-free suite did not pass (evidence remains unsealed): {summary_error}; output={failure_path}")


def _git_show(commit: str, relative: str) -> bytes:
    result = subprocess.run(
        ["git", "show", f"{commit}:{relative}"], cwd=REPO_ROOT,
        capture_output=True, check=False,
    )
    if result.returncode != 0:
        raise RuntimeError(f"Protocol198 source snapshot is missing: {commit}:{relative}")
    return result.stdout


def seal_source_qualification() -> dict[str, Any]:
    executor.require_model_free_imports()
    executor.require_absent(P198_SOURCE_QUAL)
    inventory = executor.read_json(P198_INVENTORY)
    test_record = executor.read_json(P198_TEST_ATTESTATION)
    require_status(inventory, "R3_PROTOCOL198_ORIGINAL_GATE_E_INVENTORY_VERIFIED")
    require_status(test_record, "R3_PROTOCOL198_MODEL_FREE_SUITE_PASS")
    require_zero_activity(test_record)
    if (
        inventory.get("file_count") != 17
        or test_record.get("skipped_count") != 0
        or test_record.get("failed_count") != 0
        or test_record.get("test_output_sha256") != sha256_file(P198_TEST_LOG)
    ):
        raise RuntimeError("Protocol198 Gate A/B prerequisite evidence is incomplete")
    trainer, _, _ = executor.import_runtime_modules()
    executor.require_model_free_imports()
    branch = subprocess.run(["git", "branch", "--show-current"], cwd=REPO_ROOT, check=True, capture_output=True, text=True).stdout.strip()
    head = subprocess.run(["git", "rev-parse", "HEAD"], cwd=REPO_ROOT, check=True, capture_output=True, text=True).stdout.strip()
    if branch != executor.GITHUB_BRANCH:
        raise RuntimeError(f"Protocol198 source qualification requires {executor.GITHUB_BRANCH}, got {branch}")
    paths = trainer.protocol198_source_paths()
    hashes = trainer.protocol198_source_hashes()
    if set(paths) != set(hashes) or hashes != test_record.get("source_bindings"):
        raise RuntimeError("Protocol198 source map differs from exact model-free suite bytes")
    executor.verify_source_commit_files(head, hashes, paths)
    old = executor.read_json(executor.SOURCE_QUALIFICATION)
    if (
        sha256_file(executor.SOURCE_QUALIFICATION) != binding.P197_SOURCE_QUALIFICATION_SHA256
        or old.get("source_commit") != binding.P197_SOURCE_COMMIT
        or old.get("source_paths") != executor.P197_SOURCE_PATHS
        or not isinstance(old.get("execution_source_sha256"), dict)
        or set(old["execution_source_sha256"]) != set(executor.P197_SOURCE_PATHS)
    ):
        raise RuntimeError("Protocol198 source qualification cannot carry forward the immutable P197 source record")
    observed_inputs = {
        "training_manifest_sha256": sha256_file(executor.DATA_DIR / "training_manifest.json"),
        "training_jsonl_sha256": sha256_file(executor.DATA_DIR / "selected19_sft.jsonl"),
        "model_inventory_sha256": sha256_file(trainer.MODEL_INVENTORY),
        "model_config_sha256": sha256_file(trainer.MODEL_DIR / "config.json"),
        "endpoint_manifest_sha256": sha256_file(executor.REPO_ROOT / "docs/evidence/r3_text_reconstructed_20261002/manifests/paired_n20_endpoint_manifest.json"),
    }
    expected_inputs = {
        "training_manifest_sha256": executor.EXPECTED_TRAIN_MANIFEST,
        "training_jsonl_sha256": executor.EXPECTED_TRAIN_JSONL,
        "model_inventory_sha256": executor.EXPECTED_MODEL_INVENTORY,
        "model_config_sha256": "f7c4eadfbbf522470667b797a3c89be2524832d2d599797248dc304fff447c30",
        "endpoint_manifest_sha256": executor.EXPECTED_ENDPOINT_MANIFEST,
    }
    if observed_inputs != expected_inputs or trainer.TRAINING_CONFIG.get("seed") != 17:
        raise RuntimeError("Protocol198 frozen scientific input/config hash mismatch")
    inventory_files = executor.verify_model_inventory_on_disk(trainer)
    payload = {
        "status": "R3_PROTOCOL198_SOURCE_QUALIFICATION_PASS",
        "protocol": "Protocol198",
        "source_branch": branch,
        "source_commit": head,
        "source_paths": paths,
        "execution_source_sha256": hashes,
        "training_config": trainer.TRAINING_CONFIG,
        "frozen_input_sha256": observed_inputs,
        "runtime_identity": trainer.runtime_identity(),
        "original_p197_source_qualification_sha256": binding.P197_SOURCE_QUALIFICATION_SHA256,
        "original_p197_source_commit": binding.P197_SOURCE_COMMIT,
        "original_gate_e_claim_sha256": binding.P197_GATE_E_CLAIM_SHA256,
        "original_gate_e_ready_sha256": binding.P197_GATE_E_READY_SHA256,
        "original_gate_e_final_attestation_sha256": binding.P197_GATE_E_FINAL_SHA256,
        "gate_e_inventory_sha256": sha256_file(P198_INVENTORY),
        "model_free_test_attestation_sha256": sha256_file(P198_TEST_ATTESTATION),
        "model_free_test_output_sha256": sha256_file(P198_TEST_LOG),
        "model_inventory_file_count": len(inventory_files),
        "model_inventory_file_sha256": inventory_files,
        "model_free_test_count": test_record["test_count"],
        "model_free_skipped_count": 0,
        **ZERO_ACTIVITY,
    }
    write_new_json(P198_SOURCE_QUAL, payload)
    return payload


def create_source_delta_audit() -> dict[str, Any]:
    executor.require_model_free_imports()
    executor.require_absent(P198_SOURCE_DELTA)
    qualification = executor.read_json(P198_SOURCE_QUAL)
    require_status(qualification, "R3_PROTOCOL198_SOURCE_QUALIFICATION_PASS")
    p197 = executor.read_json(executor.SOURCE_QUALIFICATION)
    old_hashes = p197.get("execution_source_sha256")
    old_paths = executor.P197_SOURCE_PATHS
    new_hashes = qualification["execution_source_sha256"]
    new_paths = qualification["source_paths"]
    if set(old_paths) - set(new_paths) or any(new_paths.get(k) != p for k, p in old_paths.items()):
        raise RuntimeError("Protocol198 source inventory does not extend the immutable P197 role/path map")
    changed_roles = sorted(role for role in old_paths if old_hashes.get(role) != new_hashes.get(role))
    if changed_roles != ["protocol197_executor", "trainer"]:
        raise RuntimeError(f"Protocol198 source delta changed unexpected P197 source roles: {changed_roles}")

    old_function_changes: dict[str, Any] = {}
    expected_function_changes = {
        "protocol197_executor": EXPECTED_EXECUTOR_CHANGED_FUNCTIONS,
        "trainer": EXPECTED_TRAINER_CHANGED_FUNCTIONS,
    }
    expected_added = {
        "protocol197_executor": EXPECTED_EXECUTOR_ADDED_FUNCTIONS,
        "trainer": EXPECTED_TRAINER_ADDED_FUNCTIONS,
    }
    for role in changed_roles:
        relative = old_paths[role]
        before = _git_show(binding.P197_SOURCE_COMMIT, relative).decode("utf-8")
        after = (REPO_ROOT / relative).read_text(encoding="utf-8")
        before_functions = binding.top_level_function_ast(before)
        after_functions = binding.top_level_function_ast(after)
        changed = sorted(name for name in before_functions.keys() & after_functions.keys()
                         if before_functions[name] != after_functions[name])
        added = sorted(after_functions.keys() - before_functions.keys())
        removed = sorted(before_functions.keys() - after_functions.keys())
        if (
            set(changed) != expected_function_changes[role]
            or set(added) != expected_added[role]
            or removed
        ):
            raise RuntimeError(f"Protocol198 function-level source delta is outside allowlist for {role}: changed={changed}, added={added}, removed={removed}")
        diff = "".join(difflib.unified_diff(
            before.splitlines(keepends=True), after.splitlines(keepends=True),
            fromfile=f"{binding.P197_SOURCE_COMMIT}:{relative}", tofile=f"working-tree:{relative}",
        )).encode("utf-8")
        old_function_changes[relative] = {
            "old_sha256": old_hashes[role],
            "new_sha256": new_hashes[role],
            "unified_diff_sha256": sha256_bytes(diff),
            "changed_functions": changed,
            "added_functions": added,
            "removed_functions": removed,
            "diff_bytes": len(diff),
        }

    for role in old_paths:
        if role not in changed_roles and old_hashes.get(role) != new_hashes.get(role):
            raise RuntimeError(f"Protocol198 unexpectedly changed immutable P197 source role: {role}")
    p197_core = _git_show(binding.P197_SOURCE_COMMIT, old_paths["trainer"]).decode("utf-8")
    current_trainer = (REPO_ROOT / old_paths["trainer"]).read_text(encoding="utf-8")
    binding.require_unchanged_function_bodies(p197_core, current_trainer, ("load_data", "train"))
    p197_exec = _git_show(binding.P197_SOURCE_COMMIT, old_paths["protocol197_executor"]).decode("utf-8")
    current_exec = (REPO_ROOT / old_paths["protocol197_executor"]).read_text(encoding="utf-8")
    binding.require_unchanged_function_bodies(
        p197_exec, current_exec,
        ("gate_e_environment", "gate_e_child_argv", "gate_e_preflight_and_dispatch",
         "validate_gate_e_ready_attestation", "validate_gate_e_rank_records",
         "require_gate_e_child_claim", "gate_e_load_only_child", "validate_gate_e_completion"),
    )
    payload = {
        "status": "R3_PROTOCOL198_SOURCE_DELTA_AUDIT_PASS",
        "protocol": "Protocol198",
        "original_p197_source_commit": binding.P197_SOURCE_COMMIT,
        "new_source_commit": qualification["source_commit"],
        "new_source_qualification_sha256": sha256_file(P198_SOURCE_QUAL),
        "p197_source_role_count": len(old_paths),
        "p198_source_role_count": len(new_paths),
        "changed_p197_roles": changed_roles,
        "unchanged_p197_roles": sorted(set(old_paths) - set(changed_roles)),
        "function_delta": old_function_changes,
        "p198_added_roles": sorted(set(new_paths) - set(old_paths)),
        "protected_functions_unchanged": ["trainer.load_data", "trainer.train", "Gate E loader/wrap/child/completion functions"],
        "frozen_training_config_unchanged": qualification["training_config"],
        "frozen_inputs_unchanged": qualification["frozen_input_sha256"],
        "runtime_identity": qualification["runtime_identity"],
        "reviewed_diff_allowlist_only": True,
        **ZERO_ACTIVITY,
    }
    write_new_json(P198_SOURCE_DELTA, payload)
    return payload


def create_carry_forward_certificate() -> dict[str, Any]:
    executor.require_model_free_imports()
    executor.require_absent(P198_CARRY)
    source = executor.read_json(P198_SOURCE_QUAL)
    delta = executor.read_json(P198_SOURCE_DELTA)
    inventory = executor.read_json(P198_INVENTORY)
    review, audit = verify_review_authority()
    require_status(source, "R3_PROTOCOL198_SOURCE_QUALIFICATION_PASS")
    require_status(delta, "R3_PROTOCOL198_SOURCE_DELTA_AUDIT_PASS")
    require_status(inventory, "R3_PROTOCOL198_ORIGINAL_GATE_E_INVENTORY_VERIFIED")
    payload = {
        "status": "R3_PROTOCOL198_GATE_E_CARRY_FORWARD_PASS",
        "protocol": "Protocol198",
        "source_commit": source["source_commit"],
        "source_branch": source["source_branch"],
        "source_qualification_sha256": sha256_file(P198_SOURCE_QUAL),
        "source_delta_audit_sha256": sha256_file(P198_SOURCE_DELTA),
        "original_p197_source_qualification_sha256": binding.P197_SOURCE_QUALIFICATION_SHA256,
        "original_p197_source_commit": binding.P197_SOURCE_COMMIT,
        "original_gate_e_claim_sha256": binding.P197_GATE_E_CLAIM_SHA256,
        "original_gate_e_ready_sha256": binding.P197_GATE_E_READY_SHA256,
        "original_gate_e_final_attestation_sha256": binding.P197_GATE_E_FINAL_SHA256,
        "gate_e_inventory_sha256": sha256_file(P198_INVENTORY),
        "review_authorization_sha256": sha256_file(executor.P198_REVIEW_AUTHORIZATION),
        "review_audit_sha256": sha256_file(executor.P198_REVIEW_AUDIT),
        "protocol_sha256": sha256_file(executor.P198_PROTOCOL_DOC),
        "source_bindings": source["execution_source_sha256"],
        "source_paths": source["source_paths"],
        "training_config": source["training_config"],
        "frozen_input_sha256": source["frozen_input_sha256"],
        "runtime_identity": source["runtime_identity"],
        "historical_gate_e": {
            "model_weight_loads": 8,
            "model_forwards": 0,
            "generation_requests": 0,
            "optimizer_updates": 0,
            "critic_calls": 0,
            "teacher_forwards": 0,
            "endpoint_trajectories": 0,
            "child_return_code": 0,
        },
        "p198_model_activity": dict(ZERO_ACTIVITY),
        "review_status": review["status"],
        "review_audit_status": audit["status"],
        "gate_e_retry_authorized": False,
        "training_retry_or_resume_authorized": False,
        "endpoint_retry_or_resume_authorized": False,
    }
    write_new_json(P198_CARRY, payload)
    return payload


def main(argv: list[str] | None = None) -> None:
    import argparse
    parser = argparse.ArgumentParser()
    parser.add_argument("mode", choices=("gate-a-inventory", "model-free-suite", "seal-source-qualification", "source-delta-audit", "carry-forward", "gate-d-preflight"))
    args = parser.parse_args(argv)
    if args.mode == "gate-a-inventory":
        result = gate_a_original_evidence_inventory()
    elif args.mode == "model-free-suite":
        result = run_model_free_suite()
    elif args.mode == "seal-source-qualification":
        result = seal_source_qualification()
    elif args.mode == "source-delta-audit":
        result = create_source_delta_audit()
    elif args.mode == "carry-forward":
        result = create_carry_forward_certificate()
    else:
        result = executor.protocol198_gate_d_preflight()
    print(json.dumps(result, sort_keys=True), flush=True)


if __name__ == "__main__":
    main()
