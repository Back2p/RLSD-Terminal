"""Fail-closed Protocol198 evidence binding shared by executor and trainer.

This module is deliberately stdlib-only.  It validates the immutable Protocol197
load-only event, the Protocol198 source qualification/carry-forward records, and
the GitHub closeout receipt before the training loader accepts a machine token.
"""

from __future__ import annotations

import ast
import hashlib
import json
from pathlib import Path
import subprocess
from typing import Any


P197_SOURCE_QUALIFICATION_SHA256 = "10683c86069995fcb56f2019127f07e04d1a23a341f00e8abdaf243fee13b8d4"
P197_GATE_E_CLAIM_SHA256 = "8bd20df45704b35fe7892c0b0b20ea1cb8664fd3d50f7999aae18b88b0142418"
P197_GATE_E_READY_SHA256 = "4dbc4e2e74f2cb60b21e2c65b09123aece021262bddfbef2caf74c2348e132c6"
P197_GATE_E_FINAL_SHA256 = "c9cac7b5b707e8bfe24507c656ef685e65f5087e6d99b7dede9adc73a7eec0a3"
P197_SOURCE_COMMIT = "cf30c1c949f959db32495682b7a57c5a9b4f6727"
GITHUB_REPOSITORY = "git@github.com:Back2p/RLSD-Terminal.git"
GITHUB_BRANCH = "research/r3-protocol197-recovery"

P197_SOURCE_QUALIFICATION = Path(
    "docs/evidence/r3_text_reconstructed_20261002/status/protocol197_20261007/qualification/source_qualification_v3.json"
)
P197_GATE_E_FINAL = Path(
    "docs/evidence/r3_text_reconstructed_20261002/status/protocol197_20261007/qualification/gate_e_model_load_only_attestation.json"
)
P197_GATE_E_READY_MIRROR = Path(
    "docs/evidence/r3_text_reconstructed_20261002/status/protocol197_20261007/qualification/gate_e_ready_to_load_attestation.json"
)
P197_GATE_E_LIFECYCLE_ROOT = Path(
    "docs/evidence/r3_text_reconstructed_20261002/status/protocol197_20261007/qualification/gate_e_model_load_only"
)
P198_ROOT = Path(
    "docs/evidence/r3_text_reconstructed_20261002/status/protocol198_20261007"
)
P198_REQUALIFICATION_ROOT = P198_ROOT / "qualification/requalification_v5"
P198_SOURCE_QUALIFICATION = P198_REQUALIFICATION_ROOT / "source_qualification.json"
P198_SOURCE_DELTA_AUDIT = P198_REQUALIFICATION_ROOT / "source_delta_audit.json"
P198_CARRY_FORWARD = P198_REQUALIFICATION_ROOT / "carry_forward_certificate.json"
P198_GATE_E_INVENTORY = P198_REQUALIFICATION_ROOT / "original_gate_e_file_inventory.json"
P198_MODEL_FREE_TEST_LOG = P198_REQUALIFICATION_ROOT / "model_free_suite_output.txt"
P198_MODEL_FREE_TEST_ATTESTATION = P198_REQUALIFICATION_ROOT / "model_free_suite_attestation.json"
P198_GATE_D_PREFLIGHT = P198_REQUALIFICATION_ROOT / "gate_d_live_premodel_preflight.json"
P198_GATE_D_PREFLIGHT_LOG = P198_REQUALIFICATION_ROOT / "gate_d_live_premodel_preflight_output.json"
P198_CLOSEOUT_REVERSE = P198_REQUALIFICATION_ROOT / "gate_e_closeout_github_reverse_verification.json"
P198_TRAINING_AUTHORIZATION = P198_REQUALIFICATION_ROOT / "R3_PROTOCOL198_MODEL_CALL_AUTHORIZED.json"
P198_TRAINING_BINDING = P198_REQUALIFICATION_ROOT / "training_execution_binding.json"
P198_AUTH_SEAL_ATTESTATION = P198_REQUALIFICATION_ROOT / "training_authorization_seal_attestation.json"
P198_TRAINING_AUTH_REVERSE = P198_REQUALIFICATION_ROOT / "training_authorization_github_reverse_verification.json"
P198_REVIEW_AUTHORIZATION = P198_ROOT / "R3_PROTOCOL198_REVIEW_AUTHORIZATION.json"
P198_PROTOCOL = Path("docs/198_R3_GATE_E_EVIDENCE_CLOSEOUT_AND_CONDITIONAL_CONTINUATION.md")
P198_REVIEW_AUDIT = P198_ROOT / "review_audit.json"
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


def require_zero_activity(record: Any) -> None:
    if not isinstance(record, dict):
        raise RuntimeError("Protocol198 model-free gate activity record must be an object")
    for key, expected in ZERO_ACTIVITY.items():
        if record.get(key) != expected:
            raise RuntimeError(f"Protocol198 model-free gate has nonzero/unknown {key}: {record.get(key)!r}")
P197_GATE_AD_REVERSE = Path(
    "docs/evidence/r3_text_reconstructed_20261002/status/protocol197_20261007/qualification/gates_a_d_github_reverse_verification.json"
)

P198_LIFECYCLE_NAMES = (
    "r3_sft_protocol197_gate_e_load_only.child_exit.json",
    "r3_sft_protocol197_gate_e_load_only.child_launch_requested.json",
    "r3_sft_protocol197_gate_e_load_only.child_process_started.json",
    "r3_sft_protocol197_gate_e_load_only.claim.json",
    "r3_sft_protocol197_gate_e_load_only.claim_attestation.json",
    "r3_sft_protocol197_gate_e_load_only.dispatch.json",
    "r3_sft_protocol197_gate_e_load_only.stdout_stderr.log",
    "r3_sft_protocol197_gate_e_load_only.supervisor_claim.lock",
    "r3_sft_protocol197_gate_e_load_only.tmux_submission_attempted.json",
)
P198_GATE_E_PATHS = tuple(
    P197_GATE_E_LIFECYCLE_ROOT / name for name in P198_LIFECYCLE_NAMES
) + tuple(
    P197_GATE_E_LIFECYCLE_ROOT / "rank_attestations" / f"rank{rank}.json"
    for rank in range(8)
) + (P197_SOURCE_QUALIFICATION, P197_GATE_E_FINAL, P197_GATE_E_READY_MIRROR)


def p198_closeout_paths(source_paths: dict[str, str]) -> list[str]:
    fixed = (
        *P198_GATE_E_PATHS,
        P197_GATE_AD_REVERSE,
        P198_GATE_E_INVENTORY,
        P198_MODEL_FREE_TEST_ATTESTATION,
        P198_MODEL_FREE_TEST_LOG,
        P198_SOURCE_QUALIFICATION,
        P198_SOURCE_DELTA_AUDIT,
        P198_CARRY_FORWARD,
        P198_REVIEW_AUTHORIZATION,
        P198_REVIEW_AUDIT,
        P198_PROTOCOL,
    )
    return list(dict.fromkeys([str(path) for path in fixed] + sorted(set(source_paths.values()))))


def sha256_bytes(raw: bytes) -> str:
    return hashlib.sha256(raw).hexdigest()


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with Path(path).open("rb") as handle:
        for chunk in iter(lambda: handle.read(4 * 1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def require_exact_recovery_binding(expected: dict[str, Any], observed: Any) -> None:
    if not isinstance(observed, dict) or set(observed) != set(expected) or observed != expected:
        raise RuntimeError("Protocol198 recovery198 binding is not an exact match")


def source_hashes_by_path(
    source_paths: dict[str, str], source_hashes: dict[str, str]
) -> dict[str, str]:
    """Translate the qualified role-keyed source map to Git's path-keyed map."""
    if set(source_paths) != set(source_hashes):
        raise RuntimeError("Protocol198 source path/hash role inventories differ")
    result = {source_paths[role]: source_hashes[role] for role in source_paths}
    if len(result) != len(source_paths):
        raise RuntimeError("Protocol198 source inventory contains duplicate paths")
    return result


def top_level_function_ast(source: str) -> dict[str, str]:
    tree = ast.parse(source)
    return {
        node.name: ast.dump(node, include_attributes=False)
        for node in tree.body
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef))
    }


def require_unchanged_function_bodies(reference: str, candidate: str, names: tuple[str, ...]) -> None:
    before = top_level_function_ast(reference)
    after = top_level_function_ast(candidate)
    missing = [name for name in names if name not in before or name not in after]
    changed = [name for name in names if name in before and name in after and before[name] != after[name]]
    if missing or changed:
        raise RuntimeError(f"Protocol198 protected function body changed/missing: {changed or missing}")


def regular_file(root: Path, relative: Path) -> Path:
    root = Path(root).resolve()
    path = root / relative
    if path.is_symlink() or not path.is_file():
        raise RuntimeError(f"Protocol198 evidence must be a regular file: {relative}")
    resolved = path.resolve(strict=True)
    if root not in resolved.parents:
        raise RuntimeError(f"Protocol198 evidence escapes repository root: {relative}")
    cursor = path.parent
    while cursor != root:
        if cursor.is_symlink():
            raise RuntimeError(f"Protocol198 evidence parent is a symlink: {relative}")
        cursor = cursor.parent
    return path


def read_json(root: Path, relative: Path) -> dict[str, Any]:
    value = json.loads(regular_file(root, relative).read_text(encoding="utf-8"))
    if not isinstance(value, dict):
        raise RuntimeError(f"Protocol198 evidence must be a JSON object: {relative}")
    return value


def verify_git_blob_set(
    root: Path,
    revision: str,
    relative_paths: list[str],
    expected_hashes: dict[str, str] | None = None,
) -> dict[str, str]:
    """Compare actual Git blobs to safe regular files under a checkout root."""
    root = Path(root).resolve()
    observed: dict[str, str] = {}
    if len(relative_paths) != len(set(relative_paths)):
        raise RuntimeError("Protocol198 Git file list contains duplicate paths")
    for relative in relative_paths:
        path = regular_file(root, Path(relative))
        raw = path.read_bytes()
        digest = sha256_bytes(raw)
        if expected_hashes is not None and expected_hashes.get(relative) != digest:
            raise RuntimeError(f"Protocol198 Git receipt hash mismatch: {relative}")
        result = subprocess.run(
            ["git", "show", f"{revision}:{relative}"],
            cwd=root, capture_output=True, check=False,
        )
        if result.returncode != 0 or result.stdout != raw:
            raise RuntimeError(f"Protocol198 Git blob mismatch: {relative}")
        observed[relative] = digest
    return observed


def require_git_ancestor(root: Path, ancestor: str, descendant: str) -> None:
    result = subprocess.run(
        ["git", "merge-base", "--is-ancestor", ancestor, descendant],
        cwd=Path(root).resolve(), capture_output=True, check=False,
    )
    if result.returncode != 0:
        raise RuntimeError(f"Protocol198 Git ancestry check failed: {ancestor} -> {descendant}")


def gate_e_lifecycle_inventory(root: Path) -> dict[str, str]:
    """Hash the exact mirrored 9 lifecycle + 8 rank files without following links."""
    root = Path(root).resolve()
    hashes: dict[str, str] = {}
    for relative in P198_GATE_E_PATHS[:17]:
        path = regular_file(root, relative)
        hashes[relative.as_posix()] = sha256_file(path)
    if len(hashes) != 17:
        raise RuntimeError("Protocol198 Gate E inventory must contain exactly 17 unique files")
    gate_e = read_json(root, P197_GATE_E_FINAL)
    expected_fields = {
        P197_GATE_E_LIFECYCLE_ROOT / P198_LIFECYCLE_NAMES[0]: "gate_e_child_exit_sha256",
        P197_GATE_E_LIFECYCLE_ROOT / P198_LIFECYCLE_NAMES[2]: "gate_e_child_process_sha256",
        P197_GATE_E_LIFECYCLE_ROOT / P198_LIFECYCLE_NAMES[3]: "gate_e_claim_sha256",
        P197_GATE_E_LIFECYCLE_ROOT / P198_LIFECYCLE_NAMES[4]: "gate_e_claim_attestation_sha256",
        P197_GATE_E_LIFECYCLE_ROOT / P198_LIFECYCLE_NAMES[5]: "gate_e_dispatch_sha256",
        P197_GATE_E_LIFECYCLE_ROOT / P198_LIFECYCLE_NAMES[6]: "gate_e_log_sha256",
        P197_GATE_E_LIFECYCLE_ROOT / P198_LIFECYCLE_NAMES[8]: "gate_e_tmux_submission_sha256",
    }
    for relative, field in expected_fields.items():
        if hashes.get(relative.as_posix()) != gate_e.get(field):
            raise RuntimeError(f"Protocol198 immutable Gate E lifecycle mismatch: {relative}")
    rank_rows = gate_e.get("gate_e_rank_attestations")
    if not isinstance(rank_rows, list) or len(rank_rows) != 8:
        raise RuntimeError("Protocol198 original Gate E attestation lacks eight rank hashes")
    for rank in range(8):
        relative = P197_GATE_E_LIFECYCLE_ROOT / "rank_attestations" / f"rank{rank}.json"
        expected = [row.get("sha256") for row in rank_rows if row.get("rank") == rank]
        if len(expected) != 1 or hashes.get(relative.as_posix()) != expected[0]:
            raise RuntimeError(f"Protocol198 immutable Gate E rank mismatch: rank{rank}")
    return hashes


def p198_recovery_binding(root: Path) -> dict[str, str]:
    """Validate the committed closeout chain and return its exact auth binding."""

    root = Path(root).resolve()
    protocol_path = regular_file(root, P198_PROTOCOL)
    review_path = regular_file(root, P198_REVIEW_AUTHORIZATION)
    p197_qual_path = regular_file(root, P197_SOURCE_QUALIFICATION)
    gate_e_path = regular_file(root, P197_GATE_E_FINAL)
    ready_path = regular_file(root, P197_GATE_E_READY_MIRROR)
    source_qual_path = regular_file(root, P198_SOURCE_QUALIFICATION)
    source_delta_path = regular_file(root, P198_SOURCE_DELTA_AUDIT)
    carry_path = regular_file(root, P198_CARRY_FORWARD)
    reverse_path = regular_file(root, P198_CLOSEOUT_REVERSE)

    review = read_json(root, P198_REVIEW_AUTHORIZATION)
    source_qual = read_json(root, P198_SOURCE_QUALIFICATION)
    delta = read_json(root, P198_SOURCE_DELTA_AUDIT)
    carry = read_json(root, P198_CARRY_FORWARD)
    reverse = read_json(root, P198_CLOSEOUT_REVERSE)
    p197_qual = read_json(root, P197_SOURCE_QUALIFICATION)
    gate_e = read_json(root, P197_GATE_E_FINAL)
    inventory = read_json(root, P198_GATE_E_INVENTORY)
    review_audit = read_json(root, P198_REVIEW_AUDIT)

    if (
        sha256_file(p197_qual_path) != P197_SOURCE_QUALIFICATION_SHA256
        or sha256_file(gate_e_path) != P197_GATE_E_FINAL_SHA256
        or sha256_file(ready_path) != P197_GATE_E_READY_SHA256
        or p197_qual.get("source_commit") != P197_SOURCE_COMMIT
        or p197_qual.get("status") != "R3_PROTOCOL197_GATES_A_D_SOURCE_QUALIFICATION_PASS"
        or gate_e.get("status") != "R3_PROTOCOL197_GATE_E_LOAD_ONLY_FSDP_MEMORY_PASS"
        or gate_e.get("source_qualification_sha256") != P197_SOURCE_QUALIFICATION_SHA256
        or gate_e.get("ready_attestation_sha256") != P197_GATE_E_READY_SHA256
        or gate_e.get("gate_e_claim_sha256") != P197_GATE_E_CLAIM_SHA256
        or gate_e.get("model_weight_loads") != 8
        or gate_e.get("rank_summary", {}).get("rank_count") != 8
        or any(gate_e.get(name) != 0 for name in (
            "model_forwards", "generation_requests", "optimizer_constructions",
            "optimizer_updates", "critic_calls", "teacher_forwards", "endpoint_trajectories",
        ))
        or inventory.get("status") != "R3_PROTOCOL198_ORIGINAL_GATE_E_INVENTORY_VERIFIED"
        or inventory.get("protocol") != "Protocol198"
        or inventory.get("host") != "lh4090-node031"
        or inventory.get("file_count") != 17
        or review_audit.get("status") != "R3_PROTOCOL198_READ_ONLY_REVIEW_COMPLETED"
        or review_audit.get("host") != "lh4090-node031"
        or review_audit.get("gate_e_attestation_sha256") != P197_GATE_E_FINAL_SHA256
        or review_audit.get("gate_e_ready_sha256") != P197_GATE_E_READY_SHA256
        or review_audit.get("gate_e_claim_sha256") != P197_GATE_E_CLAIM_SHA256
        or review_audit.get("source_qualification_v3_sha256") != P197_SOURCE_QUALIFICATION_SHA256
        or review.get("status") != "R3_PROTOCOL198_ENGINEERING_REPAIR_AND_CONDITIONAL_CONTINUATION_AUTHORIZED"
        or review.get("protocol") != "Protocol198"
        or review.get("is_executable_model_call_token") is not False
        or review.get("model_dispatch_enabled_by_this_file") is not False
        or review.get("binding_hashes", {}).get("protocol_sha256") != sha256_file(protocol_path)
        or source_qual.get("status") != "R3_PROTOCOL198_SOURCE_QUALIFICATION_PASS"
        or source_qual.get("protocol") != "Protocol198"
        or source_qual.get("original_p197_source_qualification_sha256") != P197_SOURCE_QUALIFICATION_SHA256
        or source_qual.get("original_gate_e_final_attestation_sha256") != P197_GATE_E_FINAL_SHA256
        or source_qual.get("original_gate_e_ready_sha256") != P197_GATE_E_READY_SHA256
        or source_qual.get("gate_e_inventory_sha256") != sha256_file(root / P198_GATE_E_INVENTORY)
        or source_qual.get("model_free_test_attestation_sha256") != sha256_file(root / P198_MODEL_FREE_TEST_ATTESTATION)
        or source_qual.get("model_free_test_output_sha256") != sha256_file(root / P198_MODEL_FREE_TEST_LOG)
        or delta.get("status") != "R3_PROTOCOL198_SOURCE_DELTA_AUDIT_PASS"
        or delta.get("protocol") != "Protocol198"
        or delta.get("new_source_qualification_sha256") != sha256_file(source_qual_path)
        or carry.get("status") != "R3_PROTOCOL198_GATE_E_CARRY_FORWARD_PASS"
        or carry.get("protocol") != "Protocol198"
        or carry.get("source_qualification_sha256") != sha256_file(source_qual_path)
        or carry.get("source_delta_audit_sha256") != sha256_file(source_delta_path)
        or carry.get("original_p197_source_qualification_sha256") != P197_SOURCE_QUALIFICATION_SHA256
        or carry.get("original_gate_e_claim_sha256") != P197_GATE_E_CLAIM_SHA256
        or carry.get("original_gate_e_ready_sha256") != P197_GATE_E_READY_SHA256
        or carry.get("original_gate_e_final_attestation_sha256") != P197_GATE_E_FINAL_SHA256
        or carry.get("source_commit") != source_qual.get("source_commit")
        or carry.get("protocol_sha256") != sha256_file(protocol_path)
        or reverse.get("status") != "R3_PROTOCOL198_CLOSEOUT_GITHUB_REVERSE_VERIFIED"
        or reverse.get("protocol") != "Protocol198"
        or reverse.get("repository") != GITHUB_REPOSITORY
        or reverse.get("branch") != GITHUB_BRANCH
        or reverse.get("file_sha256", {}).get(P198_CARRY_FORWARD.as_posix()) != sha256_file(carry_path)
    ):
        raise RuntimeError("Protocol198 recovery evidence chain is incomplete or mismatched")

    source_paths = source_qual.get("source_paths")
    source_hashes = source_qual.get("execution_source_sha256")
    source_commit = source_qual.get("source_commit")
    if (
        not isinstance(source_paths, dict)
        or not isinstance(source_hashes, dict)
        or set(source_paths) != set(source_hashes)
        or not isinstance(source_commit, str)
        or len(source_commit) != 40
    ):
        raise RuntimeError("Protocol198 source qualification source map is malformed")
    relative_paths = p198_closeout_paths(source_paths)
    if reverse.get("file_paths") != relative_paths:
        raise RuntimeError("Protocol198 Gate E closeout reverse receipt path set mismatch")
    hashes = reverse.get("file_sha256")
    if not isinstance(hashes, dict) or set(hashes) != set(relative_paths):
        raise RuntimeError("Protocol198 Gate E closeout reverse receipt inventory mismatch")
    verify_git_blob_set(root, reverse.get("verified_commit", ""), relative_paths, hashes)
    verify_git_blob_set(
        root,
        source_commit,
        list(source_paths.values()),
        source_hashes_by_path(source_paths, source_hashes),
    )
    lifecycle_hashes = inventory.get("file_sha256")
    observed_lifecycle_hashes = gate_e_lifecycle_inventory(root)
    if not isinstance(lifecycle_hashes, dict) or lifecycle_hashes != observed_lifecycle_hashes:
        raise RuntimeError("Protocol198 original Gate E inventory differs from the exact 17 mirrored files")
    require_git_ancestor(root, source_commit, reverse.get("verified_commit", ""))
    current_branch = subprocess.run(
        ["git", "branch", "--show-current"], cwd=root, capture_output=True,
        text=True, check=True,
    ).stdout.strip()
    if current_branch != GITHUB_BRANCH:
        raise RuntimeError(f"Protocol198 verification requires {GITHUB_BRANCH}, got {current_branch}")
    reverse_relative = str(P198_CLOSEOUT_REVERSE)
    head_blob = subprocess.run(
        ["git", "show", f"HEAD:{reverse_relative}"], cwd=root,
        capture_output=True, check=False,
    )
    if head_blob.returncode != 0 or head_blob.stdout != reverse_path.read_bytes():
        raise RuntimeError("Protocol198 closeout reverse receipt is not committed in Git HEAD")
    require_git_ancestor(root, reverse.get("verified_commit", ""), "HEAD")

    return {
        "protocol": "Protocol198",
        "source_commit": str(source_qual.get("source_commit", "")),
        "source_branch": str(source_qual.get("source_branch", "")),
        "review_authorization_sha256": sha256_file(review_path),
        "protocol_sha256": sha256_file(protocol_path),
        "original_source_qualification_sha256": P197_SOURCE_QUALIFICATION_SHA256,
        "original_gate_e_claim_sha256": P197_GATE_E_CLAIM_SHA256,
        "original_gate_e_ready_sha256": P197_GATE_E_READY_SHA256,
        "original_gate_e_final_attestation_sha256": P197_GATE_E_FINAL_SHA256,
        "source_qualification_sha256": sha256_file(source_qual_path),
        "source_delta_audit_sha256": sha256_file(source_delta_path),
        "carry_forward_certificate_sha256": sha256_file(carry_path),
        "gate_e_inventory_sha256": sha256_file(root / P198_GATE_E_INVENTORY),
        "closeout_reverse_verification_sha256": sha256_file(reverse_path),
    }
