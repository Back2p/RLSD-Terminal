"""Fail-closed parsing and classification for the frozen four-test Verifier."""

from __future__ import annotations

import re
import xml.etree.ElementTree as ET
from typing import Any


class VerifierContractError(ValueError):
    pass


_SUMMARY_FRAME = re.compile(r"^=+\s+(.*?)\s+=+$")
_SUMMARY_BODY = re.compile(
    r"^(?P<items>[0-9]+ (?:passed|failed|errors?|skipped|xfailed|xpassed|warnings?)"
    r"(?:, [0-9]+ (?:passed|failed|errors?|skipped|xfailed|xpassed|warnings?))*)"
    r" in (?P<seconds>[0-9]+(?:\.[0-9]+)?)s$"
)
_SUMMARY_ITEM = re.compile(r"([0-9]+) (passed|failed|errors?|skipped|xfailed|xpassed|warnings?)")
_COUNT_ATTRIBUTES = ("tests", "failures", "errors", "skipped")


def parse_console_summary(text: str) -> dict[str, Any]:
    """Return the single complete pytest result summary, ignoring banners/warnings."""
    candidates: list[str] = []
    for line in text.splitlines():
        framed = _SUMMARY_FRAME.fullmatch(line.strip())
        if framed and _SUMMARY_BODY.fullmatch(framed.group(1)):
            candidates.append(framed.group(1))
    if len(candidates) != 1:
        raise VerifierContractError(
            f"expected exactly one complete pytest summary, found {len(candidates)}"
        )
    match = _SUMMARY_BODY.fullmatch(candidates[0])
    assert match is not None
    counts = {"passed": 0, "failed": 0, "errors": 0, "skipped": 0,
              "xfailed": 0, "xpassed": 0, "warnings": 0}
    items = _SUMMARY_ITEM.findall(match.group("items"))
    if not items:
        raise VerifierContractError("pytest summary has no test counts")
    for raw_count, raw_kind in items:
        if raw_kind in {"error", "errors"}:
            kind = "errors"
        elif raw_kind in {"warning", "warnings"}:
            kind = "warnings"
        else:
            kind = raw_kind
        counts[kind] += int(raw_count)
    return {
        **counts,
        "duration_seconds": float(match.group("seconds")),
        "body": candidates[0],
    }


def parse_pytest_summary(
    text: str, *, expected_count: int, expected_kind: str,
) -> dict[str, int | str | float]:
    """Compatibility surface for the pinned Task126 stage validator."""
    if expected_kind not in {"passed", "failed"}:
        raise ValueError("expected_kind must be passed or failed")
    summary = parse_console_summary(text)
    if (summary[expected_kind] != expected_count
            or summary["passed"] + summary["failed"] != expected_count
            or summary["errors"] or summary["skipped"] or summary["xfailed"] or summary["xpassed"]):
        raise VerifierContractError(
            f"expected {expected_count} {expected_kind}, observed {summary['body']}"
        )
    return {
        "count": expected_count,
        "kind": expected_kind,
        "warnings": summary["warnings"],
        "duration_seconds": summary["duration_seconds"],
    }


def _parse_nonnegative_attribute(element: ET.Element, key: str) -> int:
    value = element.attrib.get(key)
    if value is None or not value.isascii() or not value.isdecimal():
        raise VerifierContractError(f"JUnit {element.tag} has missing/invalid {key}")
    return int(value)


def parse_junit_xml(xml_text: str) -> dict[str, Any]:
    """Validate one pytest JUnit suite and derive outcomes from testcase elements."""
    try:
        root = ET.fromstring(xml_text)
    except ET.ParseError as exc:
        raise VerifierContractError("JUnit XML is malformed") from exc
    if root.tag == "testsuites":
        suites = [child for child in root if child.tag == "testsuite"]
        if len(suites) != 1 or len(root) != 1:
            raise VerifierContractError("JUnit must contain exactly one testsuite")
        suite = suites[0]
    elif root.tag == "testsuite":
        suite = root
    else:
        raise VerifierContractError("JUnit root must be testsuite or testsuites")

    if any(child.tag == "testsuite" for child in suite):
        raise VerifierContractError("nested JUnit suites are not accepted")
    allowed_suite_children = {"testcase", "properties", "system-out", "system-err"}
    if any(child.tag not in allowed_suite_children for child in suite):
        raise VerifierContractError("unexpected JUnit suite child element")
    cases = [child for child in suite if child.tag == "testcase"]

    identifiers: set[str] = set()
    identity_complete = True
    outcome = {"passed": 0, "failures": 0, "errors": 0, "skipped": 0}
    failure_evidence: list[str] = []
    for case in cases:
        name = case.attrib.get("name", "")
        classname = case.attrib.get("classname", "")
        if not name or not classname:
            identity_complete = False
        else:
            identifier = f"{classname}::{name}"
            if identifier in identifiers:
                raise VerifierContractError("duplicate JUnit testcase identity")
            identifiers.add(identifier)
        markers = [child for child in case if child.tag in {"failure", "error", "skipped"}]
        if len(markers) > 1 or any(child.tag not in {"failure", "error", "skipped", "system-out", "system-err"} for child in case):
            raise VerifierContractError("JUnit testcase has ambiguous outcome elements")
        if not markers:
            outcome["passed"] += 1
        elif markers[0].tag == "failure":
            outcome["failures"] += 1
            marker = markers[0]
            failure_evidence.append(" ".join((
                marker.attrib.get("type", ""),
                marker.attrib.get("message", ""),
                marker.text or "",
            )))
        elif markers[0].tag == "error":
            outcome["errors"] += 1
        else:
            outcome["skipped"] += 1

    declared = {key: _parse_nonnegative_attribute(suite, key) for key in _COUNT_ATTRIBUTES}
    derived = {
        "tests": len(cases),
        "failures": outcome["failures"],
        "errors": outcome["errors"],
        "skipped": outcome["skipped"],
    }
    if declared != derived:
        raise VerifierContractError("JUnit suite counters disagree with testcase elements")
    if root is not suite:
        for key in _COUNT_ATTRIBUTES:
            if key in root.attrib and _parse_nonnegative_attribute(root, key) != derived[key]:
                raise VerifierContractError("JUnit root counters disagree with testcase elements")
    return {
        **outcome,
        "tests": len(cases),
        "unique_testcases": len(identifiers),
        "identity_complete": identity_complete,
        "assertion_failure_evidence": failure_evidence,
    }


def classify_result(
    *,
    junit_xml: str | None,
    returncode: int,
    stdout: str,
    expected_count: int = 4,
) -> dict[str, Any]:
    """Return a reward only for four passes or four assertion-only failures."""
    if junit_xml is None:
        return {"status": "INVALID_XML_MISSING", "reason": "JUnit XML is missing", "reward": None}
    try:
        junit = parse_junit_xml(junit_xml)
    except VerifierContractError as exc:
        return {"status": "INVALID_XML", "reason": str(exc), "reward": None}
    try:
        console = parse_console_summary(stdout)
    except VerifierContractError as exc:
        return {"status": "INVALID_CONSOLE_SUMMARY", "reason": str(exc), "reward": None,
                "junit": junit}

    console_counts = {
        "passed": console["passed"], "failures": console["failed"],
        "errors": console["errors"], "skipped": console["skipped"],
    }
    junit_counts = {key: junit[key] for key in console_counts}
    if console_counts != junit_counts:
        return {"status": "INVALID_RESULT_MISMATCH", "reason": "console/JUnit counts differ", "reward": None,
                "junit": junit, "console": console}
    if junit["errors"]:
        return {"status": "INVALID_EXECUTION_ERROR", "reason": "pytest recorded execution errors", "reward": None,
                "junit": junit, "console": console}
    if not junit["identity_complete"]:
        return {"status": "INVALID_TEST_IDENTITY", "reason": "JUnit testcase identity is incomplete", "reward": None,
                "junit": junit, "console": console}
    if junit["skipped"] or console["xfailed"] or console["xpassed"]:
        return {"status": "INVALID_SKIPPED_OR_XFAIL", "reason": "skipped/xfail outcomes are not scored", "reward": None,
                "junit": junit, "console": console}
    if junit["tests"] != expected_count or junit["unique_testcases"] != expected_count:
        return {"status": "INVALID_TEST_COUNT", "reason": f"expected {expected_count} unique cases", "reward": None,
                "junit": junit, "console": console}

    all_pass = junit["passed"] == expected_count and not junit["failures"]
    all_assertion_fail = (
        junit["failures"] == expected_count and not junit["passed"]
        and len(junit["assertion_failure_evidence"]) == expected_count
        and all("assertionerror" in value.casefold() for value in junit["assertion_failure_evidence"])
    )
    if all_pass and returncode == 0 and console["passed"] == expected_count and not console["failed"]:
        return {"status": "VALID_POSITIVE", "reason": "all tests passed", "reward": "1",
                "junit": junit, "console": console}
    if all_assertion_fail and returncode == 1 and console["failed"] == expected_count and not console["passed"]:
        return {"status": "VALID_NEGATIVE", "reason": "all tests failed by assertion", "reward": "0",
                "junit": junit, "console": console}
    return {"status": "INVALID_EXIT_OR_MIXED_RESULT", "reason": "exit code or outcome does not match a binary result",
            "reward": None, "junit": junit, "console": console}


def validate_reward(text: str, *, expected: str) -> str:
    value = text.strip()
    if expected not in {"0", "1"} or value != expected:
        raise VerifierContractError(f"expected reward {expected}, observed {value!r}")
    return value
