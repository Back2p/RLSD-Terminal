#!/usr/bin/env python3
"""Build the versioned Task137 correction without mutating Task135 inputs."""

from __future__ import annotations

import copy
import hashlib
import json
from pathlib import Path
from typing import Any


ROOT = Path(__file__).resolve().parents[2]
TASK135 = ROOT / "handoff/task135"
TASK137 = ROOT / "handoff/task137"
OLD = "0947f786662da21f668b5b33b31dd26fa4fee3caef27557f026fe99dd2a631bb"
NEW = "0947f786662da21f668b5553b31dd26fa4fee3caef27557f026fe99dd2a631bb"
SOURCE_TREE = "4db9fb21c31d850314d14ecc26ecc7e690cca17ae3707998d08b4f245179fb7a"
TESTCASE = "afd35f18ea6927770ab86076208ca48eed144d5ee8c86b08f7a2d615db4a735c"
POLICY_SHA = "9c37b41aacac182c962523d2adca7bb2fded14747339d2d1d400ad62605f5c03"
EVIDENCE_SHA = "817b6f2b7e3d09d48c64c8b696d8ea9cef8f6ecc6d5dd0e227c199f6337c4b8a"
RECHECK = TASK137 / "TASK137_SOURCE_HASH_RECHECK.json"
CHECKER = TASK137 / "runtime/task137_source_hash_recheck.py"


def sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def replace_deep(value: Any, old: str, new: str) -> Any:
    if isinstance(value, dict):
        return {key: replace_deep(child, old, new) for key, child in value.items()}
    if isinstance(value, list):
        return [replace_deep(child, old, new) for child in value]
    if isinstance(value, str):
        return value.replace(old, new)
    return value


def count_string_occurrences(value: Any, token: str) -> int:
    if isinstance(value, dict):
        return sum(count_string_occurrences(child, token) for child in value.values())
    if isinstance(value, list):
        return sum(count_string_occurrences(child, token) for child in value)
    return value.count(token) if isinstance(value, str) else 0


def canonical(value: Any) -> bytes:
    return json.dumps(value, ensure_ascii=False, sort_keys=True,
                      separators=(",", ":")).encode("utf-8")


def write_json(path: Path, value: Any) -> None:
    encoded = (json.dumps(value, ensure_ascii=False, indent=2, sort_keys=True) + "\n").encode("utf-8")
    if path.exists():
        if path.is_symlink() or not path.is_file() or path.read_bytes() != encoded:
            raise SystemExit(f"refusing to overwrite non-identical Task137 artifact: {path.name}")
        return
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("xb") as stream:
        stream.write(encoded)
        stream.flush()


def main() -> int:
    v1_policy_path = TASK135 / "config/TASK135_INDEX135_FROZEN_POLICY.json"
    v1_evidence_path = TASK135 / "config/TASK135_STATIC_COVERAGE_EVIDENCE.json"
    if sha256(v1_policy_path) != POLICY_SHA or sha256(v1_evidence_path) != EVIDENCE_SHA:
        raise SystemExit("frozen Task135 V1 identity mismatch")
    recheck = json.loads(RECHECK.read_text(encoding="utf-8"))
    if recheck.get("status") != "PASS" or recheck.get("source_tree_sha256") != SOURCE_TREE:
        raise SystemExit("independent Task137 source recheck is not PASS")
    if (recheck.get("v1_bad_digest_occurrences") != {"policy": 10, "evidence": 5}
            or recheck.get("v1_to_source_only_differences", {}).get("expected_single_logical_path_mismatch") is not True
            or recheck.get("v1_to_source_only_differences", {}).get("verifier_expected_path_mismatch_exact") is not True
            or recheck.get("v1_to_source_only_differences", {}).get("initial_state_expected_path_mismatch_exact") is not True
            or recheck.get("reference", {}).get("task_output_inventory_match") is not True
            or recheck.get("reference", {}).get("unresolved_count") != 0):
        raise SystemExit("source recheck does not prove the sole expected correction")
    if (recheck.get("source_derived_correct_digest_occurrences") != {
            "verifier_accesses": 2, "initial_state_accesses": 1, "reference_file_writes": 1}
            or recheck.get("candidate_single_path_correction", {}).get(
                "same_target_across_verifier_initial_reference") is not True):
        raise SystemExit("source recheck does not bind the same corrected target across all three sources")

    v1_policy = json.loads(v1_policy_path.read_text(encoding="utf-8"))
    v1_evidence = json.loads(v1_evidence_path.read_text(encoding="utf-8"))
    if count_string_occurrences(v1_policy, OLD) != 10 or count_string_occurrences(v1_evidence, OLD) != 5:
        raise SystemExit("Task135 V1 occurrence inventory differs from the audited 10/5 counts")

    source_recheck_sha = sha256(RECHECK)
    checker_sha = sha256(CHECKER)
    corrigendum = {
        "schema": "TASK137_POLICY_CORRIGENDUM_V1",
        "task135_v1_policy_sha256": POLICY_SHA,
        "task135_v1_evidence_sha256": EVIDENCE_SHA,
        "reason": "Independent source parsing found one logical absolute target path whose SHA256 binding was mistyped in Task135 V1; only its path identity is corrected.",
        "source_tree_sha256": SOURCE_TREE,
        "verifier_sha256": recheck["frozen_source_files"]["verifier_sha256"],
        "initial_state_sha256": recheck["frozen_source_files"]["initial_state_sha256"],
        "reference_sha256": recheck["frozen_source_files"]["reference_sha256"],
        "testcase_id_sha256": TESTCASE,
        "verifier_source_lines": [35, 146],
        "initial_state_source_line": 86,
        "old_path_sha256": OLD,
        "corrected_path_sha256": NEW,
        "independent_recheck_schema": recheck["schema"],
        "independent_recheck_sha256": source_recheck_sha,
        "independent_recheck_code_sha256": checker_sha,
        "normalization": recheck["path_normalization"],
        "semantic_change": False,
    }

    policy = replace_deep(v1_policy, OLD, NEW)
    policy["schema"] = "TASK137_INDEX135_SEMANTIC_POLICY_V2"
    policy["corrigendum"] = copy.deepcopy(corrigendum)
    evidence = replace_deep(v1_evidence, OLD, NEW)
    evidence["schema"] = "TASK137_STATIC_COVERAGE_EVIDENCE_V2"
    evidence["corrigendum"] = copy.deepcopy(corrigendum)

    # Reversibility proves all pre-existing fields are byte-equivalent after
    # restoring the V1 digest/schema; only the declared metadata is additional.
    reverse_policy = replace_deep(policy, NEW, OLD)
    reverse_policy.pop("corrigendum")
    reverse_policy["schema"] = v1_policy["schema"]
    reverse_evidence = replace_deep(evidence, NEW, OLD)
    reverse_evidence.pop("corrigendum")
    reverse_evidence["schema"] = v1_evidence["schema"]
    if canonical(reverse_policy) != canonical(v1_policy) or canonical(reverse_evidence) != canonical(v1_evidence):
        raise SystemExit("V2 contains a change beyond the declared path/schema correction")
    policy_semantics = copy.deepcopy(policy)
    evidence_semantics = copy.deepcopy(evidence)
    policy_semantics.pop("corrigendum")
    evidence_semantics.pop("corrigendum")
    if (count_string_occurrences(policy_semantics, OLD) != 0
            or count_string_occurrences(evidence_semantics, OLD) != 0
            or count_string_occurrences(policy, OLD) != 1
            or count_string_occurrences(evidence, OLD) != 1):
        raise SystemExit("V2 semantic payload retains the old digest or corrigendum linkage is malformed")
    if count_string_occurrences(policy, NEW) != 11 or count_string_occurrences(evidence, NEW) != 6:
        raise SystemExit("V2 corrected-digest occurrence counts are unexpected")

    out_policy = TASK137 / "config/TASK137_INDEX135_SEMANTIC_POLICY_V2.json"
    out_evidence = TASK137 / "config/TASK137_STATIC_COVERAGE_EVIDENCE_V2.json"
    write_json(out_policy, policy)
    write_json(out_evidence, evidence)
    print(json.dumps({
        "status": "PASS",
        "task135_v1_policy_sha256": POLICY_SHA,
        "task135_v1_evidence_sha256": EVIDENCE_SHA,
        "source_recheck_sha256": source_recheck_sha,
        "v2_policy_sha256": sha256(out_policy),
        "v2_evidence_sha256": sha256(out_evidence),
        "old_digest_occurrences_after": {"policy_semantics": 0, "evidence_semantics": 0,
                                         "policy_corrigendum": 1, "evidence_corrigendum": 1},
        "corrected_digest_occurrences_after": {"policy": 11, "evidence": 6},
        "semantic_reverse_comparison": "PASS",
    }, ensure_ascii=False, indent=2, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
