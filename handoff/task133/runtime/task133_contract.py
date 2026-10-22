"""Task133 per-task validation built on the audited Task132 JUnit semantics."""

from __future__ import annotations

import hashlib
import re
from typing import Any, Mapping

import task132_verifier_contract as base


SHA256_RE = re.compile(r"^[0-9a-f]{64}$")


class Task133ContractError(ValueError):
    pass


def sha256_bytes(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def validate_config(config: Mapping[str, Any]) -> None:
    if config.get("schema") != "TASK133_TASK_ENV_CONFIG_V1":
        raise Task133ContractError("Task133 task configuration schema mismatch")
    task_id = config.get("task_id")
    synthetic = config.get("synthetic_only") is True
    valid_task_id = (
        isinstance(task_id, str)
        and (re.fullmatch(r"synthetic-task133-[a-z0-9-]+", task_id) if synthetic
             else re.fullmatch(r"task_000000_[0-9a-f]{8}", task_id))
    )
    if not valid_task_id:
        raise Task133ContractError("Task133 task identity is invalid")
    if synthetic and config.get("formal_claim_created") is not False:
        raise Task133ContractError("synthetic Task133 configuration cannot authorize a formal Claim")
    verifier = config.get("verifier")
    initial = config.get("initial_state")
    source = config.get("source")
    if not all(isinstance(value, dict) for value in (verifier, initial, source)):
        raise Task133ContractError("Task133 configuration omits a required identity section")
    for section, count_key, ids_key in (
        (verifier, "expected_case_count", "expected_case_id_sha256"),
        (initial, "expected_case_count", "expected_case_id_sha256"),
    ):
        count, ids = section.get(count_key), section.get(ids_key)
        if (type(count) is not int or count < 1 or not isinstance(ids, list)
                or len(ids) != count or len(set(ids)) != count
                or any(not isinstance(item, str) or not SHA256_RE.fullmatch(item) for item in ids)):
            raise Task133ContractError("Task133 frozen testcase identities are incomplete")
    missing = verifier.get("negative_semantics", {}).get("expected_missing_output_path_sha256")
    if not isinstance(missing, dict):
        raise Task133ContractError("Task133 negative-case policy is missing")
    allowed_ids = set(verifier["expected_case_id_sha256"])
    if any(case_id not in allowed_ids or not SHA256_RE.fullmatch(str(path_sha))
           for case_id, path_sha in missing.items()):
        raise Task133ContractError("Task133 negative-case policy exceeds the frozen testcase/path set")
    for key in ("tree_sha256",):
        if not SHA256_RE.fullmatch(str(source.get(key, ""))):
            raise Task133ContractError("Task133 source identity is invalid")
    files = source.get("files")
    if not isinstance(files, dict) or not files or any(
        not isinstance(name, str) or not isinstance(digest, str) or not SHA256_RE.fullmatch(digest)
        for name, digest in files.items()
    ):
        raise Task133ContractError("Task133 source-file identities are invalid")
    if not synthetic:
        build = config.get("build")
        reference = config.get("reference")
        reset = config.get("reset")
        required_packages = build.get("required_debian_packages") if isinstance(build, dict) else None
        if (not isinstance(build, dict)
                or build.get("container_python_version_prefix") != "3.10."
                or not isinstance(required_packages, list) or not required_packages
                or len(required_packages) != len(set(required_packages))
                or any(not isinstance(item, str) or not re.fullmatch(r"[a-z0-9.+-]+", item)
                       for item in required_packages)):
            raise Task133ContractError("Task133 build/runtime package identity is incomplete")
        if (not isinstance(reference, dict) or not SHA256_RE.fullmatch(str(reference.get("sha256", "")))
                or reference.get("mode_octal") != "600"):
            raise Task133ContractError("Task133 Reference identity is invalid")
        if (not isinstance(reset, dict) or reset.get("normalization") !=
                "recursive /home/user entries, type, mode, size, content SHA256; OS identity, uid/gid, cwd and fixed tool availability/version; excludes mtime, container ID/hostname and transient PIDs"
                or reset.get("fresh_instances") != 2):
            raise Task133ContractError("Task133 reset normalization contract is invalid")


def classify_result(
    *, config: Mapping[str, Any], junit_xml: str | None, returncode: int,
    stdout: str, phase: str,
) -> dict[str, Any]:
    validate_config(config)
    if phase not in {"pristine", "reference"}:
        return {"status": "INVALID_PHASE", "reason": "unknown verifier phase", "reward": None}
    verifier = config["verifier"]
    negative = verifier["negative_semantics"]["expected_missing_output_path_sha256"]
    if junit_xml is None:
        return {"status": "INVALID_XML_MISSING", "reason": "JUnit XML is missing", "reward": None}
    try:
        junit = base.parse_junit_xml(junit_xml)
    except base.VerifierContractError as exc:
        return {"status": "INVALID_XML", "reason": str(exc), "reward": None}
    try:
        console = base.parse_console_summary(stdout)
    except base.VerifierContractError as exc:
        return {"status": "INVALID_CONSOLE_SUMMARY", "reason": str(exc), "reward": None,
                "junit": junit}

    console_counts = {"passed": console["passed"], "failures": console["failed"],
                      "errors": console["errors"], "skipped": console["skipped"]}
    junit_counts = {key: junit[key] for key in console_counts}
    if console_counts != junit_counts:
        return {"status": "INVALID_RESULT_MISMATCH", "reason": "console/JUnit counts differ",
                "reward": None, "junit": junit, "console": console}
    if junit["errors"]:
        return {"status": "INVALID_EXECUTION_ERROR", "reason": "pytest recorded execution errors",
                "reward": None, "junit": junit, "console": console}
    if not junit["identity_complete"]:
        return {"status": "INVALID_TEST_IDENTITY", "reason": "JUnit testcase identity is incomplete",
                "reward": None, "junit": junit, "console": console}
    if junit["skipped"] or console["xfailed"] or console["xpassed"]:
        return {"status": "INVALID_SKIPPED_OR_XFAIL", "reason": "skipped/xfail outcomes are not scored",
                "reward": None, "junit": junit, "console": console}
    expected_count = verifier["expected_case_count"]
    if (junit["tests"] != expected_count or junit["unique_testcases"] != expected_count):
        return {"status": "INVALID_TEST_COUNT", "reason": "frozen testcase count mismatch",
                "reward": None, "junit": junit, "console": console}
    expected_ids = set(verifier["expected_case_id_sha256"])
    if (len(expected_ids) != expected_count or set(junit["case_id_sha256"]) != expected_ids):
        return {"status": "INVALID_TEST_IDENTITY", "reason": "testcase identities differ from frozen set",
                "reward": None, "junit": junit, "console": console}

    if (junit["passed"] == expected_count and not junit["failures"] and returncode == 0
            and console["passed"] == expected_count and not console["failed"]):
        return {"status": "VALID_POSITIVE", "reason": "all frozen tests passed", "reward": "1",
                "junit": junit, "console": console}

    allowlist = negative if phase == "pristine" else {}
    failures_are_task_negatives = (
        junit["failures"] > 0
        and len(junit["failure_records"]) == junit["failures"]
        and junit["passed"] + junit["failures"] == expected_count
        and all(
            item["exception_type"] == "AssertionError"
            or (phase == "pristine"
                and item["exception_type"] == "FileNotFoundError"
                and item["case_id_sha256"] in allowlist
                and item["target_path_sha256"] == allowlist.get(item["case_id_sha256"]))
            for item in junit["failure_records"]
        )
    )
    if (phase == "pristine" and failures_are_task_negatives and returncode == 1
            and console["failed"] == junit["failures"]):
        return {"status": "VALID_NEGATIVE",
                "reason": "the complete suite ran normally and every failed test is an audited task-negative",
                "reward": "0", "junit": junit, "console": console}
    return {"status": "INVALID_EXIT_OR_MIXED_RESULT",
            "reason": "exit code or outcome does not match the phase contract",
            "reward": None, "junit": junit, "console": console}


def classify_initial_state(
    *, config: Mapping[str, Any], junit_xml: str | None,
    returncode: int, stdout: str,
) -> dict[str, Any]:
    validate_config(config)
    if junit_xml is None:
        return {"status": "INVALID_XML_MISSING", "reason": "initial-state JUnit XML missing"}
    try:
        junit = base.parse_junit_xml(junit_xml)
        console = base.parse_console_summary(stdout)
    except base.VerifierContractError as exc:
        return {"status": "INVALID_INITIAL_STATE_RESULT", "reason": str(exc)}
    initial = config["initial_state"]
    counts_match = (
        junit["tests"] == initial["expected_case_count"]
        and junit["unique_testcases"] == initial["expected_case_count"]
        and set(junit["case_id_sha256"]) == set(initial["expected_case_id_sha256"])
        and junit["passed"] == initial["expected_case_count"]
        and not junit["failures"] and not junit["errors"] and not junit["skipped"]
        and console["passed"] == initial["expected_case_count"]
        and not console["failed"] and not console["errors"] and not console["skipped"]
        and not console["xfailed"] and not console["xpassed"]
        and returncode == 0
    )
    return {
        "status": "INITIAL_STATE_PASS" if counts_match else "INVALID_INITIAL_STATE_RESULT",
        "junit": junit,
        "console": console,
        "returncode": returncode,
    }
