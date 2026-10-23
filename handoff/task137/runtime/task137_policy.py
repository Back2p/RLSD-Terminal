"""Task135 frozen-policy binding and runtime source verification for Task137."""

from __future__ import annotations

import ast
import hashlib
import json
import os
import re
import sys
from collections import Counter
from pathlib import Path
from typing import Any, Mapping

import task137_semantics as audit
import task137_source_hash_recheck as independent_source_audit
from task137_policy_contract import Task137PolicyError, validate_v2_lineage


_SHA256_RE = re.compile(r"^[0-9a-f]{64}$")


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for block in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest()


def sha256_text(value: str) -> str:
    return hashlib.sha256(value.encode("utf-8")).hexdigest()


def canonical_json_sha256(value: Any) -> str:
    return hashlib.sha256(json.dumps(value, ensure_ascii=False, sort_keys=True,
                                     separators=(",", ":")).encode("utf-8")).hexdigest()


def validate_runtime_policy_artifacts(config: Mapping[str, Any],
                                      runtime_root: Path = Path("/task137")) -> dict[str, str]:
    """Bind mounted policy/evidence bytes to both config hashes and embedded lineage."""
    semantic = config.get("semantic_audit")
    if not isinstance(semantic, Mapping) or config.get("synthetic_only") is True:
        raise Task137PolicyError("formal policy identity bundle is absent")
    records = {
        "TASK135_INDEX135_FROZEN_POLICY.json": (
            semantic.get("policy_v1_sha256"), semantic.get("policy_v1")),
        "TASK135_STATIC_COVERAGE_EVIDENCE.json": (
            semantic.get("policy_evidence_v1_sha256"), semantic.get("policy_evidence_v1")),
        "TASK137_INDEX135_SEMANTIC_POLICY_V2.json": (
            semantic.get("policy_sha256"), semantic.get("policy")),
        "TASK137_STATIC_COVERAGE_EVIDENCE_V2.json": (
            semantic.get("policy_evidence_sha256"), semantic.get("policy_evidence")),
        "TASK137_SOURCE_HASH_RECHECK.json": (
            semantic.get("source_recheck_sha256"), semantic.get("source_recheck")),
        "task137_source_hash_recheck.py": (
            semantic.get("source_recheck_code_sha256"), None),
    }
    observed: dict[str, str] = {}
    for name, (expected, embedded) in records.items():
        path = runtime_root / name
        if (not isinstance(expected, str) or not _SHA256_RE.fullmatch(expected)
                or not path.is_file() or path.is_symlink()):
            raise Task137PolicyError(f"required frozen policy identity is unavailable: {name}")
        digest = sha256_file(path)
        if digest != expected:
            raise Task137PolicyError(f"mounted policy artifact SHA mismatch: {name}")
        if embedded is not None:
            try:
                mounted_json = json.loads(path.read_text(encoding="utf-8"))
            except (OSError, UnicodeDecodeError, json.JSONDecodeError) as exc:
                raise Task137PolicyError(f"mounted policy artifact is not valid JSON: {name}") from exc
            if canonical_json_sha256(embedded) != canonical_json_sha256(mounted_json):
                raise Task137PolicyError(f"embedded policy data differs from mounted JSON: {name}")
        observed[name] = digest
    return observed


def assertion_inventory(path: Path) -> dict[str, dict[int, str]]:
    source = path.read_text(encoding="utf-8")
    tree = ast.parse(source, filename=path.name)
    result: dict[str, dict[int, str]] = {}
    for function, _classes, case_id in audit._test_functions(tree, path.name):
        sites: dict[int, str] = {}
        for node in audit._executed_nodes(function):
            if isinstance(node, ast.Assert):
                line = int(node.lineno)
                if line in sites:
                    raise Task137PolicyError("multiple assertion nodes share one source line")
                sites[line] = sha256_text(ast.dump(node, include_attributes=False))
        if case_id in result:
            raise Task137PolicyError("duplicate pytest testcase identity in frozen source")
        result[case_id] = sites
    return result


def testcase_function_inventory(path: Path) -> dict[str, str]:
    """Map each frozen pytest testcase identity to its exact Python function."""
    tree = ast.parse(path.read_text(encoding="utf-8"), filename=path.name)
    result: dict[str, str] = {}
    for function, _classes, case_id in audit._test_functions(tree, path.name):
        if case_id in result:
            raise Task137PolicyError("duplicate pytest testcase identity in frozen source")
        result[case_id] = function.name
    return result


def _assertions_as_pairs(items: Any) -> set[tuple[int, str]]:
    if not isinstance(items, list):
        raise Task137PolicyError("frozen assertion inventory is not a list")
    pairs: set[tuple[int, str]] = set()
    for item in items:
        if not isinstance(item, dict) or type(item.get("line")) is not int:
            raise Task137PolicyError("frozen assertion site is malformed")
        digest = item.get("sha256")
        if not isinstance(digest, str) or len(digest) != 64:
            raise Task137PolicyError("frozen assertion hash is malformed")
        pair = (item["line"], digest)
        if pair in pairs:
            raise Task137PolicyError("frozen assertion site is duplicated")
        pairs.add(pair)
    return pairs


def source_span_digest_status(*, expected: str, observed: str,
                              source_sha_verified: bool,
                              runtime_python: tuple[int, int],
                              allow_python310_ast_dump_variance: bool) -> str:
    """Compare version-sensitive ast.dump spans after exact source-byte binding.

    Task135's span digest was produced by the fixed Python 3.12 analyzer. The
    Ubuntu 22.04 task image uses Python 3.10, whose FunctionDef AST omits the
    Python 3.12 ``type_params`` field. In that one explicitly supported runtime,
    exact frozen-file SHA plus testcase, assertion-site, and path checks provide
    the portable source binding; no semantic policy is relaxed.
    """
    if (not isinstance(expected, str) or not _SHA256_RE.fullmatch(expected)
            or not isinstance(observed, str) or not _SHA256_RE.fullmatch(observed)):
        raise Task137PolicyError("frozen testcase source-span digest is malformed")
    if expected == observed:
        return "AST_SPAN_HASH_MATCH"
    if source_sha_verified is not True:
        raise Task137PolicyError("cross-version AST span cannot replace frozen source SHA verification")
    if (allow_python310_ast_dump_variance is True
            and runtime_python == (3, 10)):
        return "EXACT_SOURCE_SHA_AND_FINE_GRAINED_BINDINGS"
    raise Task137PolicyError("frozen testcase source span differs from policy")


def reconcile_reviewed_legacy_warnings(
    audit_result: Mapping[str, Any], evidence_v1: Mapping[str, Any]
) -> dict[str, int]:
    """Accept only the exact Task135-reviewed non-file analyzer warnings.

    The legacy analyzer calls process-table command matching a path operation
    and flags one bounded directory enumeration. Those cases were reviewed in
    immutable Task135 evidence. This reconciliation does not waive any new or
    changed filesystem-access warning.
    """
    reviewed = evidence_v1.get("reviewed_non_file_observations")
    source_analysis = evidence_v1.get("source_analysis")
    if not isinstance(reviewed, list) or not isinstance(source_analysis, dict):
        raise Task137PolicyError("Task135 reviewed-warning evidence is missing")

    expected: Counter[tuple[str, str, int, str, str]] = Counter()
    for item in reviewed:
        if not isinstance(item, dict):
            raise Task137PolicyError("Task135 reviewed-warning entry is malformed")
        source = item.get("source")
        case_id = item.get("case_id_sha256")
        line = item.get("line")
        operation = item.get("analyzer_operation")
        expression_sha = item.get("expression_sha256")
        if (source not in {"verifier", "initial_state"}
                or not isinstance(case_id, str) or not _SHA256_RE.fullmatch(case_id)
                or type(line) is not int or line < 1
                or not isinstance(operation, str) or not operation
                or not isinstance(expression_sha, str) or not _SHA256_RE.fullmatch(expression_sha)
                or not isinstance(item.get("resolution"), str) or not item["resolution"]):
            raise Task137PolicyError("Task135 reviewed-warning identity is invalid")
        expected[(source, case_id, line, operation, expression_sha)] += 1
    if any(count != 1 for count in expected.values()):
        raise Task137PolicyError("Task135 reviewed-warning identities are duplicated")

    actual: Counter[tuple[str, str, int, str, str]] = Counter()

    def collect(source: str, cases: Any) -> None:
        if not isinstance(cases, list):
            raise Task137PolicyError(f"legacy {source} analyzer cases are missing")
        seen_cases: set[str] = set()
        for case in cases:
            if not isinstance(case, dict):
                raise Task137PolicyError(f"legacy {source} analyzer case is malformed")
            case_id = case.get("case_id_sha256")
            if not isinstance(case_id, str) or not _SHA256_RE.fullmatch(case_id) or case_id in seen_cases:
                raise Task137PolicyError(f"legacy {source} analyzer testcase identity is invalid")
            seen_cases.add(case_id)
            warnings = case.get("unresolved_file_accesses")
            if not isinstance(warnings, list):
                raise Task137PolicyError(f"legacy {source} warning list is malformed")
            for warning in warnings:
                if not isinstance(warning, dict):
                    raise Task137PolicyError(f"legacy {source} warning is malformed")
                line = warning.get("line")
                operation = warning.get("operation")
                expression_sha = warning.get("expression_sha256")
                if (type(line) is not int or line < 1
                        or not isinstance(operation, str) or not operation
                        or not isinstance(expression_sha, str) or not _SHA256_RE.fullmatch(expression_sha)
                        or warning.get("path_sha256") is not None):
                    raise Task137PolicyError(f"legacy {source} warning is not a reviewed non-file observation")
                actual[(source, case_id, line, operation, expression_sha)] += 1

    collect("verifier", audit_result.get("cases"))
    initial_inventory = audit_result.get("initial_state_path_inventory")
    if not isinstance(initial_inventory, dict):
        raise Task137PolicyError("legacy initial-state path inventory is missing")
    collect("initial_state", initial_inventory.get("cases"))

    if actual != expected:
        raise Task137PolicyError("legacy analyzer warnings differ from exact Task135-reviewed observations")

    expected_counts = {
        "verifier": source_analysis.get("task134_verifier_unresolved_warning_count"),
        "initial_state": source_analysis.get("task134_initial_state_unresolved_warning_count"),
        "reviewed_total": source_analysis.get("reviewed_non_file_warning_count"),
    }
    observed_counts = {
        "verifier": sum(count for (source, *_), count in actual.items() if source == "verifier"),
        "initial_state": sum(count for (source, *_), count in actual.items() if source == "initial_state"),
    }
    observed_counts["reviewed_total"] = observed_counts["verifier"] + observed_counts["initial_state"]
    if observed_counts != expected_counts:
        raise Task137PolicyError("legacy analyzer warning counts differ from frozen Task135 evidence")
    initial_inventory = audit_result["initial_state_path_inventory"]
    if (audit_result.get("unresolved_file_access_count") != observed_counts["verifier"]
            or initial_inventory.get("unresolved_file_access_count") != observed_counts["initial_state"]):
        raise Task137PolicyError("legacy analyzer aggregate warning counts differ from case-level records")
    return observed_counts


def validate_reconciled_static_coverage(
    audit_result: Mapping[str, Any],
    source_check: Mapping[str, Any],
    evidence_v1: Mapping[str, Any],
) -> dict[str, Any]:
    """Resolve the legacy analyzer status only after exact, independent checks."""
    warning_counts = reconcile_reviewed_legacy_warnings(audit_result, evidence_v1)
    reference = evidence_v1.get("reference")
    source_analysis = evidence_v1.get("source_analysis")
    if not isinstance(reference, dict) or not isinstance(source_analysis, dict):
        raise Task137PolicyError("Task135 reference warning evidence is missing")
    reference_warning_count = len(audit_result.get("unresolved_reference_writes", []))
    expected_reference_warning_count = reference.get("shell_parser_warning_count")
    if (audit_result.get("coverage_status") != "STATIC_COVERAGE_UNRESOLVED"
            or reference_warning_count != expected_reference_warning_count
            or expected_reference_warning_count != source_analysis.get("reference_shell_parser_warning_count")
            or reference.get("shell_parser_warnings_reconciled") is not True
            or source_check.get("status") != "PASS"
            or source_check.get("reference_independent_parser_status") != "PASS"
            or source_check.get("reviewed_legacy_warning_counts") != warning_counts
            or source_check.get("inherited_line_parser_unresolved_count") != reference_warning_count):
        raise Task137PolicyError("static coverage is not fully explained by the exact frozen reviewed warnings")
    return {
        "raw_analyzer_status": audit_result["coverage_status"],
        "effective_status": "STATIC_COVERAGE_COMPLETE_AFTER_EXACT_RECONCILIATION",
        "reviewed_non_file_warning_counts": warning_counts,
        "reviewed_reference_shell_warning_count": reference_warning_count,
        "independent_source_check": source_check["status"],
    }


def runtime_path_bindings(test_file: Path, policy: Mapping[str, Any]) -> dict[str, str]:
    """Resolve only policy-listed paths using the frozen static analyzer."""
    verifier = policy.get("verifier", {})
    initial = policy.get("initial_state", {})
    reference = policy.get("reference", {})
    if policy.get("schema") == "TASK141_INDEX133_SEMANTIC_POLICY_V1":
        wanted = set(reference.get("created_file_path_sha256", []))
        wanted.update(reference.get("created_directory_path_sha256", []))
        wanted.update(initial.get("required_present_directory_path_sha256", []))
    else:
        wanted = set(initial.get("expected_absent_output_path_sha256", []))
        wanted.add(initial.get("policy_directory_path_sha256"))
        wanted.update(reference.get("created_directory_path_sha256", []))
    if None in wanted or not wanted:
        raise Task137PolicyError("Task135 policy path inventory is incomplete")
    tree = ast.parse(test_file.read_text(encoding="utf-8"), filename=test_file.name)
    module_values = audit._module_path_values(tree)
    found: dict[str, set[str]] = {digest: set() for digest in wanted}
    for node in ast.walk(tree):
        resolved = audit._path_expr(node, module_values)
        if resolved is None:
            continue
        normalized = audit._normalized_task_path(resolved)
        digest = sha256_text(normalized)
        if digest in found:
            found[digest].add(normalized)
    bindings: dict[str, str] = {}
    for digest, candidates in found.items():
        if len(candidates) != 1:
            raise Task137PolicyError("a frozen task path cannot be uniquely resolved from source")
        bindings[digest] = next(iter(candidates))
    expected_files = set(reference.get("created_file_path_sha256", []))
    if not expected_files.issubset(bindings):
        raise Task137PolicyError("a reference-created file path is not bound")
    if bindings.get(initial.get("policy_directory_path_sha256")) is None:
        raise Task137PolicyError("the policy directory path is not bound")
    return bindings


def validate_task137_runtime_sources(
    *,
    policy_v1: Mapping[str, Any],
    evidence_v1: Mapping[str, Any],
    policy: Mapping[str, Any],
    evidence: Mapping[str, Any],
    source_recheck: Mapping[str, Any],
    policy_v1_sha256: str,
    evidence_v1_sha256: str,
    source_recheck_sha256: str,
    source_recheck_code_sha256: str,
    verifier_path: Path,
    initial_state_path: Path,
    reference_path: Path | None,
    phase: str = "reference",
    declared_path_bindings: Mapping[str, str] | None = None,
    allow_python310_ast_dump_variance: bool = False,
) -> dict[str, Any]:
    """Recheck frozen inputs required by a phase without leaking Reference to Pristine.

    The host preflight calls this with ``phase="reference"`` and the actual
    source-tree script.  A Pristine container calls it with ``phase="pristine"``
    and no Reference path; the source-recheck receipt and V2 lineage still bind
    the expected Reference identity and output inventory without opening or
    mounting the answer script.
    """
    if phase not in {"pristine", "reference"}:
        raise Task137PolicyError("runtime source validation phase is unsupported")
    if (phase == "pristine" and reference_path is not None) or (
            phase == "reference" and reference_path is None):
        raise Task137PolicyError("Reference source visibility does not match the runtime phase")
    try:
        lineage = validate_v2_lineage(
            policy_v1=policy_v1, evidence_v1=evidence_v1,
            policy_v2=policy, evidence_v2=evidence, source_recheck=source_recheck,
            policy_v1_sha256=policy_v1_sha256, evidence_v1_sha256=evidence_v1_sha256,
            source_recheck_sha256=source_recheck_sha256,
            source_recheck_code_sha256=source_recheck_code_sha256,
        )
    except Task137PolicyError:
        raise

    if sha256_file(verifier_path) != policy["verifier"]["sha256"]:
        raise Task137PolicyError("frozen Verifier source SHA differs from Task137 V2 policy")
    if sha256_file(initial_state_path) != policy["initial_state"]["sha256"]:
        raise Task137PolicyError("frozen initial-state source SHA differs from Task137 V2 policy")
    frozen_reference_sha = policy["reference"]["sha256"]
    source_files = source_recheck.get("frozen_source_files")
    if (not isinstance(source_files, Mapping)
            or source_files.get("reference_sha256") != frozen_reference_sha):
        raise Task137PolicyError("V2 lineage does not bind the frozen Reference identity")
    if reference_path is not None and sha256_file(reference_path) != frozen_reference_sha:
        raise Task137PolicyError("frozen Reference source SHA differs from Task137 V2 policy")

    audit_result = audit.audit_test_semantics(verifier_path, reference_path, initial_state_path)
    declared_cases = {item["case_id_sha256"]: item for item in policy["verifier"]["cases"]}
    audited_cases = {item["case_id_sha256"]: item for item in audit_result["cases"]}
    if len(declared_cases) != 5 or set(declared_cases) != set(audited_cases):
        raise Task137PolicyError("raw frozen Verifier testcase inventory differs from policy")
    actual_sites = assertion_inventory(verifier_path)
    if set(actual_sites) != set(declared_cases):
        raise Task137PolicyError("AST assertion inventory does not match frozen testcase identities")
    source_span_statuses: dict[str, str] = {}
    for case_id, declared in declared_cases.items():
        observed = audited_cases[case_id]
        source_span_statuses[case_id] = source_span_digest_status(
            expected=declared.get("source_span_sha256"),
            observed=observed.get("source_span_sha256"),
            source_sha_verified=(sha256_file(verifier_path) == policy["verifier"]["sha256"]),
            runtime_python=tuple(sys.version_info[:2]),
            allow_python310_ast_dump_variance=allow_python310_ast_dump_variance,
        )
        declared_accesses = sorted(
            (item.get("line"), item.get("operation"), item.get("path_sha256"))
            for item in declared.get("file_accesses", [])
        )
        observed_accesses = sorted(
            (item.get("line"), item.get("operation"), item.get("path_sha256"))
            for item in observed.get("file_accesses", [])
        )
        if observed_accesses != declared_accesses:
            raise Task137PolicyError("raw frozen testcase file accesses differ from policy")
        actual_pair = {(line, digest) for line, digest in actual_sites[case_id].items()}
        if actual_pair != _assertions_as_pairs(declared.get("assertion_sites")):
            raise Task137PolicyError("AST assertion line/hash inventory differs from Task137 V2 policy")

    initial_cases = {item["case_id_sha256"]: item for item in policy["initial_state"]["cases"]}
    initial_sites = assertion_inventory(initial_state_path)
    if len(initial_cases) != 5 or set(initial_cases) != set(initial_sites):
        raise Task137PolicyError("raw initial-state testcase inventory differs from policy")
    for case_id, declared in initial_cases.items():
        actual_pair = {(line, digest) for line, digest in initial_sites[case_id].items()}
        if actual_pair != _assertions_as_pairs(declared.get("assertion_sites")):
            raise Task137PolicyError("initial-state assertion line/hash differs from Task135 policy")

    reviewed_warning_counts = reconcile_reviewed_legacy_warnings(audit_result, evidence_v1)
    reference_warning_count = evidence_v1.get("reference", {}).get("shell_parser_warning_count")
    if (type(reference_warning_count) is not int
            or evidence_v1.get("reference", {}).get("shell_parser_warnings_reconciled") is not True):
        raise Task137PolicyError("legacy Reference parser warning identity is absent from frozen evidence")
    expected_outputs = set(policy["reference"]["created_file_path_sha256"])
    expected_dirs = set(policy["reference"]["created_directory_path_sha256"])
    reference_result = None
    if reference_path is not None:
        if (len(audit_result.get("unresolved_reference_writes", []))
                != reference_warning_count):
            raise Task137PolicyError("legacy Reference parser warnings differ from frozen reviewed evidence")
        # The inherited line-oriented shell analyzer cannot parse this frozen
        # Reference's compound commands. Re-parse its actual mounted bytes and
        # require exact output and directory inventories in Reference mode.
        reference_result = independent_source_audit.audit_reference(
            reference_path, dict(policy["reference"]), initial_cwd="/home/user",
            initial_variables={"HOME": "/home/user"},
        )
        if (reference_result.get("source_sha256") != frozen_reference_sha
                or set(reference_result.get("file_write_path_sha256", [])) != expected_outputs
                or set(reference_result.get("directory_write_path_sha256", [])) != expected_dirs
                or reference_result.get("file_write_inventory_match") is not True
                or reference_result.get("directory_write_inventory_match") is not True
                or reference_result.get("task_output_inventory_match") is not True
                or reference_result.get("unresolved_count") != 0):
            raise Task137PolicyError("independent raw Reference task-output inventory differs from Task137 V2 policy")
    else:
        # Pristine still verifies the complete policy lineage and the frozen
        # source-recheck's exact output inventory, but never opens the script.
        source_reference = source_recheck.get("reference")
        if (not isinstance(source_reference, Mapping)
                or source_reference.get("source_sha256") != frozen_reference_sha
                or set(source_reference.get("file_write_path_sha256", [])) != expected_outputs
                or set(source_reference.get("directory_write_path_sha256", [])) != expected_dirs
                or source_reference.get("file_write_inventory_match") is not True
                or source_reference.get("directory_write_inventory_match") is not True
                or source_reference.get("task_output_inventory_match") is not True
                or source_reference.get("unresolved_count") != 0):
            raise Task137PolicyError("frozen V2 source evidence does not bind the Reference output inventory")

    bindings = runtime_path_bindings(verifier_path, policy)
    if declared_path_bindings is not None and dict(declared_path_bindings) != bindings:
        raise Task137PolicyError("runtime path bindings differ from source-derived policy paths")
    return {
        "status": "PASS",
        "lineage": lineage,
        "policy_schema": policy["schema"],
        "verifier_sha256": sha256_file(verifier_path),
        "initial_state_sha256": sha256_file(initial_state_path),
        "reference_sha256": (sha256_file(reference_path) if reference_path is not None
                             else frozen_reference_sha),
        "reference_source_read": reference_path is not None,
        "reference_mount_required": phase == "reference",
        "verifier_case_count": len(declared_cases),
        "initial_state_case_count": len(initial_cases),
        "assertion_site_count": sum(len(sites) for sites in actual_sites.values()),
        "source_span_validation": {
            "runtime_python": sys.version.split()[0],
            "status": ("AST_SPAN_HASH_MATCH" if all(
                value == "AST_SPAN_HASH_MATCH" for value in source_span_statuses.values()
            ) else "EXACT_SOURCE_SHA_AND_FINE_GRAINED_BINDINGS"),
            "cross_version_case_count": sum(
                value == "EXACT_SOURCE_SHA_AND_FINE_GRAINED_BINDINGS"
                for value in source_span_statuses.values()
            ),
            "cross_version_case_ids": sorted(
                case_id for case_id, value in source_span_statuses.items()
                if value == "EXACT_SOURCE_SHA_AND_FINE_GRAINED_BINDINGS"
            ),
        },
        "reference_task_output_files": len(expected_outputs),
        "reference_task_output_directories": len(expected_dirs),
        "reference_independent_parser_status": "PASS" if reference_result is not None else "HOST_PREVALIDATED_NOT_MOUNTED",
        "reviewed_legacy_warning_counts": reviewed_warning_counts,
        "inherited_line_parser_unresolved_count": reference_warning_count,
        "runtime_path_binding_sha256": hashlib.sha256(
            str(sorted(bindings.items())).encode("utf-8")
        ).hexdigest(),
    }


def observe_pristine_path_state(config: Mapping[str, Any]) -> dict[str, Any]:
    """Read only the predeclared output paths and the conditional output directory."""
    if config.get("schema") == "TASK148_TASK_ENV_CONFIG_V1":
        try:
            try:
                import task148_policy
            except ModuleNotFoundError:
                from handoff.task148.runtime import task148_policy
            return task148_policy.observe_output_state(config)
        except (ImportError, KeyError, TypeError, OSError, ValueError) as exc:
            raise Task137PolicyError("Task148 initial path-state inspection failed closed") from exc
    if config.get("schema") == "TASK142_TASK_ENV_CONFIG_V1":
        try:
            import task142_policy
            return task142_policy.observe_pristine_path_state(config)
        except (ImportError, KeyError, TypeError, OSError, ValueError) as exc:
            raise Task137PolicyError("Task142 Pristine path-state inspection failed closed") from exc
    if config.get("schema") == "TASK141_TASK_ENV_CONFIG_V1":
        try:
            import task141_policy
            return task141_policy.observe_pristine_path_state(config)
        except (ImportError, KeyError, TypeError, OSError) as exc:
            raise Task137PolicyError("Task141 Pristine path-state inspection failed closed") from exc
    policy = config["semantic_audit"]["policy"]
    bindings = config["runtime_path_bindings"]
    initial = policy["initial_state"]
    directory_sha = initial["policy_directory_path_sha256"]
    directory_raw = bindings.get(directory_sha)
    if not isinstance(directory_raw, str):
        raise Task137PolicyError("conditional output directory binding is absent")
    directory = Path(directory_raw)
    if not os.path.lexists(directory):
        directory_state = "ABSENT"
    elif directory.is_symlink() or not directory.is_dir():
        return {"status": "INVALID", "directory_state": "INVALID_DIRECTORY_OBJECT"}
    else:
        directory_state = "PRESENT_WITHOUT_REFERENCE_ARTIFACTS"

    output_states: dict[str, str] = {}
    for digest in policy["reference"]["created_file_path_sha256"]:
        raw = bindings.get(digest)
        if not isinstance(raw, str):
            raise Task137PolicyError("a reference-created output binding is absent")
        path = Path(raw)
        if os.path.lexists(path):
            output_states[digest] = "PRESENT"
        else:
            output_states[digest] = "ABSENT"
    if any(value != "ABSENT" for value in output_states.values()):
        return {"status": "INVALID", "directory_state": directory_state,
                "output_states": output_states}
    return {"status": "PASS", "directory_state": directory_state,
            "output_states": output_states}


def validate_runtime_verifier_source(
    config: Mapping[str, Any], verifier_path: Path, *, phase: str = "reference",
    reference_path: Path | None = None,
) -> dict[str, Any]:
    """Bind mounted sources needed by this phase; Pristine never reads Reference."""
    if phase not in {"pristine", "reference"}:
        raise Task137PolicyError("unsupported verifier-source validation phase")
    if (phase == "pristine" and reference_path is not None) or (
            phase == "reference" and reference_path is None):
        raise Task137PolicyError("Reference source path does not match the phase contract")
    if config.get("schema") == "TASK148_TASK_ENV_CONFIG_V1":
        try:
            try:
                import task148_policy
            except ModuleNotFoundError:
                from handoff.task148.runtime import task148_policy
            return task148_policy.validate_runtime_sources(
                dict(config), verifier_path, phase=phase, reference_path=reference_path)
        except (ImportError, OSError, ValueError, TypeError, KeyError) as exc:
            raise Task137PolicyError("Task148 runtime source validation failed closed") from exc
    if config.get("schema") == "TASK142_TASK_ENV_CONFIG_V1":
        try:
            import task142_policy
            semantic = config["semantic_audit"]
            policy_name = "TASK142_INDEX136_SEMANTIC_POLICY_V1.json"
            evidence_name = "TASK142_INDEX136_STATIC_COVERAGE_EVIDENCE_V1.json"
            policy_path = Path(__file__).with_name(policy_name)
            evidence_path = Path(__file__).with_name(evidence_name)
            if (not policy_path.is_file() or not evidence_path.is_file()
                    or sha256_file(policy_path) != semantic.get("policy_sha256")
                    or sha256_file(evidence_path) != semantic.get("evidence_sha256")):
                raise Task137PolicyError("Task142 staged policy/evidence bytes differ from config identity")
            disk_policy = json.loads(policy_path.read_text(encoding="utf-8"))
            disk_evidence = json.loads(evidence_path.read_text(encoding="utf-8"))
            if (disk_policy != semantic.get("policy")
                    or disk_evidence != semantic.get("policy_evidence")):
                raise Task137PolicyError("Task142 staged policy/evidence objects differ from config")
            result = task142_policy.validate_runtime_sources(
                disk_policy, disk_evidence, config, verifier_path,
                Path(__file__).with_name("test_initial_state.py"), reference_path, phase,
            )
            return result
        except (ImportError, OSError, ValueError, TypeError, KeyError) as exc:
            if isinstance(exc, Task137PolicyError):
                raise
            raise Task137PolicyError("Task142 runtime source validation failed closed") from exc
    if config.get("schema") == "TASK141_TASK_ENV_CONFIG_V1":
        try:
            import task141_policy
            semantic = config["semantic_audit"]
            policy_path = Path(__file__).with_name("TASK141_INDEX133_SEMANTIC_POLICY_V1.json")
            evidence_path = Path(__file__).with_name("TASK141_INDEX133_STATIC_COVERAGE_EVIDENCE_V1.json")
            if (not policy_path.is_file() or not evidence_path.is_file()
                    or sha256_file(policy_path) != semantic.get("policy_sha256")
                    or sha256_file(evidence_path) != semantic.get("evidence_sha256")):
                raise Task137PolicyError("Task141 staged policy/evidence bytes differ from config identity")
            disk_policy = json.loads(policy_path.read_text(encoding="utf-8"))
            disk_evidence = json.loads(evidence_path.read_text(encoding="utf-8"))
            if (disk_policy != semantic.get("policy")
                    or disk_evidence != semantic.get("policy_evidence")):
                raise Task137PolicyError("Task141 staged policy/evidence objects differ from config")
            initial_path = Path(__file__).with_name("test_initial_state.py")
            result = task141_policy.validate_policy(
                disk_policy, disk_evidence,
                expected_policy_sha256=semantic["policy_sha256"],
                expected_evidence_sha256=semantic["evidence_sha256"],
                verifier_path=verifier_path, initial_state_path=initial_path,
                reference_path=reference_path, phase=phase, config=config,
            )
            return result
        except (ImportError, OSError, ValueError, TypeError, KeyError) as exc:
            if isinstance(exc, Task137PolicyError):
                raise
            raise Task137PolicyError("Task141 runtime source validation failed closed") from exc
    if config.get("synthetic_only") is True:
        if sha256_file(verifier_path) != config["verifier"]["sha256"]:
            raise Task137PolicyError("synthetic verifier SHA mismatch")
        actual = assertion_inventory(verifier_path)
        policy_cases = config["semantic_audit"]["policy"]["verifier_cases"]
        declared = {
            item["case_id_sha256"]: {
                site["line"]: site["sha256"] for site in item.get("assertion_sites", [])
            }
            for item in policy_cases
        }
        if actual != declared:
            raise Task137PolicyError("synthetic verifier assertion inventory differs")
        if reference_path is not None and sha256_file(reference_path) != config["reference"]["sha256"]:
            raise Task137PolicyError("synthetic Reference SHA mismatch")
        return {"status": "PASS", "case_count": len(actual),
                "reference_source_read": reference_path is not None}

    policy = config["semantic_audit"]["policy"]
    semantic = config["semantic_audit"]
    validate_runtime_policy_artifacts(config)
    source_binding = validate_task137_runtime_sources(
        policy_v1=semantic["policy_v1"], evidence_v1=semantic["policy_evidence_v1"],
        policy=policy, evidence=semantic["policy_evidence"],
        source_recheck=semantic["source_recheck"],
        policy_v1_sha256=semantic["policy_v1_sha256"],
        evidence_v1_sha256=semantic["policy_evidence_v1_sha256"],
        source_recheck_sha256=semantic["source_recheck_sha256"],
        source_recheck_code_sha256=semantic["source_recheck_code_sha256"],
        verifier_path=verifier_path,
        initial_state_path=Path("/task137/test_initial_state.py"),
        reference_path=reference_path,
        phase=phase,
        declared_path_bindings=config["runtime_path_bindings"],
        allow_python310_ast_dump_variance=(
            tuple(sys.version_info[:2]) == (3, 10)
            and config["build"]["container_python_version_prefix"] == "3.10."
        ),
    )
    if sha256_file(verifier_path) != policy["verifier"]["sha256"]:
        raise Task137PolicyError("mounted Verifier SHA differs from Task135 policy")
    actual = assertion_inventory(verifier_path)
    declared = {
        item["case_id_sha256"]: {
            site["line"]: site["sha256"] for site in item.get("assertion_sites", [])
        }
        for item in policy["verifier"]["cases"]
    }
    if actual != declared:
        raise Task137PolicyError("mounted Verifier AST assertion inventory differs from policy")
    bindings = runtime_path_bindings(verifier_path, policy)
    if bindings != dict(config["runtime_path_bindings"]):
        raise Task137PolicyError("mounted Verifier path resolution differs from frozen bindings")
    return {"status": "PASS", "verifier_sha256": sha256_file(verifier_path),
            "case_count": len(actual),
            "assertion_site_count": sum(len(sites) for sites in actual.values()),
            "reference_source_read": source_binding["reference_source_read"],
            "source_span_validation": source_binding["source_span_validation"]}
