"""Task134 fail-closed, per-case Pristine and Reference result contract."""

from __future__ import annotations

import re
from typing import Any, Mapping

import task132_verifier_contract as base
from task134_semantics import SemanticAuditError, validate_policy_coverage


SHA256_RE = re.compile(r"^[0-9a-f]{64}$")
PHASES = ("pristine", "reference", "reset-01", "reset-02")


class Task134ContractError(ValueError):
    pass


def _require_digest(value: Any, label: str) -> None:
    if not isinstance(value, str) or not SHA256_RE.fullmatch(value):
        raise Task134ContractError(f"invalid {label} SHA256")


def validate_config(config: Mapping[str, Any]) -> None:
    if config.get("schema") != "TASK134_TASK_ENV_CONFIG_V1":
        raise Task134ContractError("Task134 config schema mismatch")
    task_id, index = config.get("task_id"), config.get("ordered_index")
    synthetic = config.get("synthetic_only") is True
    valid_identity = (
        isinstance(task_id, str) and task_id == "synthetic-task134-four-phase"
        and type(index) is int and index == 0 and config.get("formal_claim_created") is False
    ) if synthetic else (
        isinstance(task_id, str) and re.fullmatch(r"task_000000_[0-9a-f]{8}", task_id)
        and type(index) is int and index in {150, 135}
    )
    if not valid_identity:
        raise Task134ContractError("Task134 task identity is invalid")
    source = config.get("source")
    verifier = config.get("verifier")
    semantic = config.get("semantic_audit")
    initial = config.get("initial_state")
    reference = config.get("reference")
    container_identity = config.get("container_identity")
    build = config.get("build")
    reset = config.get("reset")
    if not all(isinstance(value, dict) for value in (
            source, verifier, semantic, initial, reference, container_identity, build, reset)):
        raise Task134ContractError("Task134 config omits a required identity section")
    if (type(container_identity.get("uid")) is not int or container_identity["uid"] != 0
            or type(container_identity.get("gid")) is not int or container_identity["gid"] != 0
            or container_identity.get("home") != "/home/user"
            or container_identity.get("capabilities") != ["DAC_OVERRIDE"]
            or container_identity.get("capability_masks") != {"CapEff": "0x2", "CapPrm": "0x2",
                                                                "CapInh": "0x0", "CapBnd": "0x2"}
            or container_identity.get("privilege_mode") != "container-root-single-capability"):
        raise Task134ContractError("Task134 container identity must bind UID 0 with only DAC_OVERRIDE")
    _require_digest(source.get("tree_sha256"), "source tree")
    _require_digest(verifier.get("sha256"), "Verifier")
    _require_digest(initial.get("sha256"), "initial-state test")
    _require_digest(reference.get("sha256"), "Reference")
    expected_ids = verifier.get("expected_case_id_sha256")
    expected_count = verifier.get("expected_case_count")
    if (type(expected_count) is not int or expected_count < 1 or not isinstance(expected_ids, list)
            or len(expected_ids) != expected_count or len(set(expected_ids)) != expected_count
            or any(not SHA256_RE.fullmatch(str(item)) for item in expected_ids)):
        raise Task134ContractError("Verifier case identity is incomplete")
    audit = semantic.get("audit")
    policy = semantic.get("policy")
    if not isinstance(audit, dict) or not isinstance(policy, dict):
        raise Task134ContractError("Task134 static semantic audit or policy is missing")
    if (audit.get("schema") != "TASK134_STATIC_SEMANTIC_AUDIT_V1"
            or audit.get("verifier_sha256") != verifier["sha256"]
            or audit.get("reference_sha256") != reference["sha256"]
            or audit.get("case_id_sha256") != expected_ids
            or audit.get("case_count") != expected_count):
        raise Task134ContractError("static semantic audit is not bound to the frozen source")
    initial_inventory = audit.get("initial_state_path_inventory")
    if initial_inventory is not None and initial_inventory.get("sha256") != initial.get("sha256"):
        raise Task134ContractError("initial-state source inventory SHA differs from the frozen file")
    try:
        coverage = validate_policy_coverage(audit, policy)
    except SemanticAuditError as exc:
        raise Task134ContractError(str(exc)) from exc
    if coverage["status"] != "PASS":
        raise Task134ContractError("static semantic audit did not establish complete policy coverage")
    initial_ids = initial.get("expected_case_id_sha256")
    initial_count = initial.get("expected_case_count")
    if (type(initial_count) is not int or initial_count < 1
            or not isinstance(initial_ids, list) or len(initial_ids) != initial_count
            or any(not isinstance(item, str) or not SHA256_RE.fullmatch(item) for item in initial_ids)
            or len(set(initial_ids)) != initial_count):
        raise Task134ContractError("initial-state test identity is incomplete")
    if reference.get("mode_octal") not in {"600", "644", "755"}:
        raise Task134ContractError("Reference mode is invalid")
    if (build.get("platform") != "linux/amd64"
            or build.get("container_python_version_prefix") != "3.10."
            or not isinstance(build.get("required_debian_packages"), list)
            or not build["required_debian_packages"]):
        raise Task134ContractError("build/runtime identity is incomplete")
    if reset.get("fresh_instances") != 2 or not isinstance(reset.get("normalization"), str):
        raise Task134ContractError("Reset contract is invalid")


def classify_initial_state(*, config: Mapping[str, Any], junit_xml: str | None,
                           returncode: int, stdout: str) -> dict[str, Any]:
    validate_config(config)
    if junit_xml is None:
        return {"status": "INVALID_XML_MISSING", "reason": "initial-state JUnit XML missing"}
    try:
        junit = base.parse_junit_xml(junit_xml)
        console = base.parse_console_summary(stdout)
    except base.VerifierContractError as exc:
        return {"status": "INVALID_INITIAL_STATE_RESULT", "reason": str(exc)}
    expected = config["initial_state"]
    passed = (
        junit["tests"] == expected["expected_case_count"]
        and junit["unique_testcases"] == expected["expected_case_count"]
        and junit["case_id_sha256"] == sorted(expected["expected_case_id_sha256"])
        and junit["passed"] == expected["expected_case_count"]
        and not junit["failures"] and not junit["errors"] and not junit["skipped"]
        and console["passed"] == expected["expected_case_count"]
        and not console["failed"] and not console["errors"] and not console["skipped"]
        and not console["xfailed"] and not console["xpassed"] and returncode == 0
    )
    return {"status": "INITIAL_STATE_PASS" if passed else "INVALID_INITIAL_STATE_RESULT",
            "junit": junit, "console": console, "returncode": returncode}


def classify_result(*, config: Mapping[str, Any], junit_xml: str | None, returncode: int,
                    stdout: str, phase: str) -> dict[str, Any]:
    validate_config(config)
    if phase not in {"pristine", "reference"}:
        return {"status": "INVALID_PHASE", "reason": "unsupported verifier phase", "reward": None}
    if junit_xml is None:
        return {"status": "INVALID_XML_MISSING", "reason": "JUnit XML is missing", "reward": None}
    try:
        junit = base.parse_junit_xml(junit_xml)
        console = base.parse_console_summary(stdout)
    except base.VerifierContractError as exc:
        return {"status": "INVALID_STRUCTURED_RESULT", "reason": str(exc), "reward": None}
    console_counts = {"passed": console["passed"], "failures": console["failed"],
                      "errors": console["errors"], "skipped": console["skipped"]}
    junit_counts = {key: junit[key] for key in console_counts}
    verifier = config["verifier"]
    expected_ids = verifier["expected_case_id_sha256"]
    if console_counts != junit_counts:
        return {"status": "INVALID_RESULT_MISMATCH", "reason": "console and JUnit counters differ", "reward": None}
    if (junit["tests"] != verifier["expected_case_count"]
            or junit["unique_testcases"] != verifier["expected_case_count"]
            or junit["case_id_sha256"] != sorted(expected_ids)
            or not junit["identity_complete"]):
        return {"status": "INVALID_TEST_IDENTITY_OR_COUNT", "reason": "frozen test inventory differs", "reward": None}
    if junit["errors"] or junit["skipped"] or console["xfailed"] or console["xpassed"]:
        return {"status": "INVALID_EXECUTION_ERROR_OR_SKIP", "reason": "errors, skips, xfail or xpass are not scored", "reward": None}

    failures = junit["failure_records"]
    failed_ids = [item.get("case_id_sha256") for item in failures]
    if len(failed_ids) != junit["failures"] or len(set(failed_ids)) != len(failed_ids):
        return {"status": "INVALID_FAILURE_IDENTITY", "reason": "failure identity is incomplete or duplicated", "reward": None}
    cases = {item["case_id_sha256"]: item for item in config["semantic_audit"]["policy"]["cases"]}

    if phase == "reference":
        if (junit["passed"] == verifier["expected_case_count"] and not failures
                and returncode == 0 and console["passed"] == verifier["expected_case_count"]):
            return {"status": "VALID_POSITIVE", "reason": "all frozen verifier cases passed",
                    "reward": "1", "junit": junit, "console": console}
        return {"status": "INVALID_REFERENCE_NOT_ALL_PASS", "reason": "Reference did not pass every frozen case", "reward": None,
                "junit": junit, "console": console}

    if not failures or returncode != 1 or console["failed"] != len(failures):
        return {"status": "INVALID_PRISTINE_EXIT_OR_EMPTY_NEGATIVE", "reason": "Pristine must complete with at least one declared task-negative", "reward": None,
                "junit": junit, "console": console}
    allowed_by_case: dict[str, list[dict[str, Any]]] = {}
    for record in failures:
        case_id = record.get("case_id_sha256")
        policy = cases.get(case_id)
        if policy is None or policy.get("pristine_expected") != "TASK_NEGATIVE":
            return {"status": "INVALID_UNDECLARED_NEGATIVE_CASE", "reason": "a failed case is not preclassified as a task-negative", "reward": None,
                    "junit": junit, "console": console}
        matched = False
        for mode in policy["allowed_failure_modes"]:
            if record.get("exception_type") != mode["exception_type"]:
                continue
            if mode["exception_type"] == "FileNotFoundError":
                if record.get("target_path_sha256") != mode.get("target_path_sha256"):
                    continue
            matched = True
            break
        if not matched:
            return {"status": "INVALID_UNEXPECTED_FAILURE_SEMANTICS", "reason": "failure does not match its exact pre-audited per-case semantics", "reward": None,
                    "junit": junit, "console": console}
        allowed_by_case[case_id] = policy["allowed_failure_modes"]

    expected_negative_ids = {case_id for case_id, policy in cases.items()
                             if policy["pristine_expected"] == "TASK_NEGATIVE"}
    if set(failed_ids) != expected_negative_ids:
        return {"status": "INVALID_PRISTINE_CASE_OUTCOME", "reason": "observed per-case outcomes differ from the frozen Pristine contract", "reward": None,
                "junit": junit, "console": console}
    passed_ids = set(junit["case_id_sha256"]) - set(failed_ids)
    if any(cases[item]["pristine_expected"] != "PASS" for item in passed_ids):
        return {"status": "INVALID_PRISTINE_EXPECTED_FAILURE_DID_NOT_FAIL", "reason": "preclassified negative case unexpectedly passed", "reward": None,
                "junit": junit, "console": console}
    return {"status": "VALID_NEGATIVE", "reason": "complete suite matches the frozen per-case task-negative contract",
            "reward": "0", "junit": junit, "console": console,
            "per_case_outcomes": {item: "FAILED_TASK_NEGATIVE" for item in sorted(failed_ids)}
                | {item: "PASSED" for item in sorted(passed_ids)}}
