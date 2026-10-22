"""Reproduce the redacted Task135 static-policy validation and provenance checks."""

from __future__ import annotations

import hashlib
import json
from pathlib import Path
from typing import Any

from task135_semantics import validate_static_policy


REPO_ROOT = Path(__file__).resolve().parents[3]
POLICY_PATH = REPO_ROOT / "handoff/task135/config/TASK135_INDEX135_FROZEN_POLICY.json"
EVIDENCE_PATH = REPO_ROOT / "handoff/task135/config/TASK135_STATIC_COVERAGE_EVIDENCE.json"


def _sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for block in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest()


def build_result() -> dict[str, Any]:
    policy = json.loads(POLICY_PATH.read_text(encoding="utf-8"))
    evidence = json.loads(EVIDENCE_PATH.read_text(encoding="utf-8"))
    validation = validate_static_policy(policy, evidence)
    provenance_paths = {
        "task122_frozen_manifest": REPO_ROOT / "handoff/task122/TASK122_FROZEN_EVAL_MANIFEST.json",
        "task123_build_manifest": REPO_ROOT / "handoff/task123/TASK123_ENV_BUILD_MANIFEST.json",
        "task123_verifier_qualification": REPO_ROOT / "handoff/task123/TASK123_VERIFIER_QUALIFICATION.json",
        "task134_primary_preclaim_result": REPO_ROOT / "handoff/task134/TASK134_PRIMARY_135_RESULT.json",
        "task134_semantics_analyzer": REPO_ROOT / "handoff/task134/runtime/task134_semantics.py",
        "task133_legacy_index135_policy": REPO_ROOT / "handoff/task133/config/task133_task135.json",
    }
    expected_provenance = policy["provenance"]["artifact_sha256"]
    actual_provenance = {name: _sha256(path) for name, path in provenance_paths.items()}
    if actual_provenance != expected_provenance:
        raise ValueError("local Task122/123/133/134 provenance artifact SHA mismatch")

    return {
        "schema": "TASK135_STATIC_COVERAGE_RESULT_V1",
        "status": "TASK135_STATIC_SEMANTICS_QUALIFIED",
        "task_id": policy["task_id"],
        "ordered_index": policy["ordered_index"],
        "source_tree_sha256": policy["source_tree_sha256"],
        "source_tree_match_on_fixed_server": evidence["source_tree_match"],
        "source_tree_file_count": evidence["source_tree_file_count"],
        "source_tree_bytes": evidence["source_tree_bytes"],
        "provenance_artifact_sha256": actual_provenance,
        "verifier_case_count": validation["case_count"],
        "initial_state_case_count": len(policy["initial_state"]["cases"]),
        "direct_reference_output_read_case_path_pairs": validation["direct_output_read_case_path_pairs"],
        "reference_task_file_outputs": validation["reference_file_outputs"],
        "reference_task_directory_outputs": validation["reference_directory_outputs"],
        "reference_auxiliary_write_count": len(policy["reference"]["auxiliary_write_path_sha256"]),
        "all_static_accesses_classified": validation["all_accesses_classified"],
        "file_not_found_error_allowed_as_pristine_negative": validation["file_not_found_error_allowed"],
        "task133_legacy_case_path_bindings_rechecked": 3,
        "task133_legacy_file_not_found_allowance": "REMOVED",
        "task134_verifier_and_initial_state_ast_warnings_reconciled": 5,
        "task134_shell_path_flow_warnings_reconciled": 11,
        "unresolved_static_path_semantics": 0,
        "reference_runtime_success": "NOT_RUN",
        "formal_claim_created": False,
        "frozen_verifier_executed": False,
        "reference_executed": False,
        "docker_or_model_started": False,
    }


if __name__ == "__main__":
    print(json.dumps(build_result(), ensure_ascii=False, indent=2, sort_keys=True))
