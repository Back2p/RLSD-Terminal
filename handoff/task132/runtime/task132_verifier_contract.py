"""Task132 fail-closed pytest/JUnit scoring with a frozen negative-case policy.

Only the two output-file absences established by the Task130 read-only audit
may count as ordinary Pristine failures. Paths and case names stay private:
the runtime contract binds them by SHA256 only.
"""

from __future__ import annotations

import ast
import hashlib
import re
import xml.etree.ElementTree as ET
from typing import Any, Mapping, Sequence


class VerifierContractError(ValueError):
    pass


FROZEN_TEST_SHA256 = "4c12e08e66ca5350bb42d2c22e2a6be486d56d8eaabf8f109ffe34c7a922fd15"
FROZEN_CASE_ID_SHA256 = frozenset({
    "a8162798bc85fd81fd676f3da2e4edf3510b3e317485a85b7c7580171fd1d6d1",
    "577327f2cc564dfc0ea231cc9add68082e2b728273dbc80c4b951317777f2d4e",
    "3f6679351dfcc0bc6bbd04fe7d9d5fe28acd529e5dc19e8f5914c728a43e40d1",
    "3384fe37f6bc709fc67ef79f4149db869b5e0bf6409c6a91b2bd7012448fc8f8",
})
FROZEN_NEGATIVE_ABSENCE_ALLOWLIST = {
    "577327f2cc564dfc0ea231cc9add68082e2b728273dbc80c4b951317777f2d4e":
        "635292aaeefc6e8fd3b19178659d7f3d42d67cd9e739751c03d222539204751c",
    "3384fe37f6bc709fc67ef79f4149db869b5e0bf6409c6a91b2bd7012448fc8f8":
        "df08ff9d4c1b4b5c63c828bc43894bdf6f3143bf27aefc262622960b2e24dab0",
}

_SUMMARY_FRAME = re.compile(r"^=+\s+(.*?)\s+=+$")
_SUMMARY_BODY = re.compile(
    r"^(?P<items>[0-9]+ (?:passed|failed|errors?|skipped|xfailed|xpassed|warnings?)"
    r"(?:, [0-9]+ (?:passed|failed|errors?|skipped|xfailed|xpassed|warnings?))*)"
    r" in (?P<seconds>[0-9]+(?:\.[0-9]+)?)s$"
)
_SUMMARY_ITEM = re.compile(r"([0-9]+) (passed|failed|errors?|skipped|xfailed|xpassed|warnings?)")
_COUNT_ATTRIBUTES = ("tests", "failures", "errors", "skipped")
_SHA256_RE = re.compile(r"^[0-9a-f]{64}$")


def sha256_text(value: str) -> str:
    return hashlib.sha256(value.encode("utf-8")).hexdigest()


def parse_console_summary(text: str) -> dict[str, Any]:
    """Return the one complete pytest result summary, ignoring banners/warnings."""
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
    return {**counts, "duration_seconds": float(match.group("seconds"),), "body": candidates[0]}


def _parse_nonnegative_attribute(element: ET.Element, key: str) -> int:
    value = element.attrib.get(key)
    if value is None or not value.isascii() or not value.isdecimal():
        raise VerifierContractError(f"JUnit {element.tag} has missing/invalid {key}")
    return int(value)


def _exception_type(marker: ET.Element, text: str) -> str:
    declared = marker.attrib.get("type", "").rsplit(".", 1)[-1].strip()
    if declared:
        return declared
    matches = re.findall(r"\b([A-Za-z_][A-Za-z_0-9]*(?:Error|Exception))\s*:", text)
    return matches[-1] if matches else "UNKNOWN"


def _missing_path_sha256(text: str) -> str | None:
    """Hash only a standard FileNotFoundError target; never expose its path."""
    phrase = "No such file or directory:"
    for line in text.splitlines():
        offset = line.find(phrase)
        if offset < 0:
            continue
        raw = line[offset + len(phrase):].strip()
        if len(raw) < 2 or raw[0] not in {"'", '"'}:
            continue
        quote = raw[0]
        escaped = False
        end = None
        for index in range(1, len(raw)):
            char = raw[index]
            if escaped:
                escaped = False
            elif char == "\\":
                escaped = True
            elif char == quote:
                end = index + 1
                break
        if end is None:
            continue
        try:
            value = ast.literal_eval(raw[:end])
        except (SyntaxError, ValueError):
            continue
        if isinstance(value, str) and value.startswith("/") and "\x00" not in value:
            return sha256_text(value)
    return None


def parse_junit_xml(xml_text: str) -> dict[str, Any]:
    """Validate one pytest suite and retain only hashed testcase/failure details."""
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
    case_id_hashes: list[str] = []
    identity_complete = True
    outcome = {"passed": 0, "failures": 0, "errors": 0, "skipped": 0}
    failure_records: list[dict[str, str | None]] = []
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
            case_id_hashes.append(sha256_text(identifier))

        markers = [child for child in case if child.tag in {"failure", "error", "skipped"}]
        if (len(markers) > 1 or any(child.tag not in {
                "failure", "error", "skipped", "system-out", "system-err"
        } for child in case)):
            raise VerifierContractError("JUnit testcase has ambiguous outcome elements")
        if not markers:
            outcome["passed"] += 1
            continue
        marker = markers[0]
        if marker.tag == "failure":
            outcome["failures"] += 1
            marker_text = " ".join((marker.attrib.get("type", ""),
                                    marker.attrib.get("message", ""), marker.text or ""))
            failure_records.append({
                "case_id_sha256": sha256_text(f"{classname}::{name}") if name and classname else None,
                "exception_type": _exception_type(marker, marker_text),
                "target_path_sha256": _missing_path_sha256(marker_text),
                "marker_sha256": sha256_text(marker_text),
            })
        elif marker.tag == "error":
            outcome["errors"] += 1
        else:
            outcome["skipped"] += 1

    declared = {key: _parse_nonnegative_attribute(suite, key) for key in _COUNT_ATTRIBUTES}
    derived = {"tests": len(cases), "failures": outcome["failures"],
               "errors": outcome["errors"], "skipped": outcome["skipped"]}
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
        "case_id_sha256": sorted(case_id_hashes),
        "failure_records": failure_records,
    }


def _validated_allowlist(value: Mapping[str, str] | None) -> dict[str, str]:
    allowlist = dict(FROZEN_NEGATIVE_ABSENCE_ALLOWLIST if value is None else value)
    if any(not _SHA256_RE.fullmatch(case) or not _SHA256_RE.fullmatch(path)
           for case, path in allowlist.items()):
        raise VerifierContractError("negative file-absence allowlist contains an invalid digest")
    if len(allowlist) > 4:
        raise VerifierContractError("negative file-absence allowlist exceeds testcase budget")
    return allowlist


def classify_result(
    *,
    junit_xml: str | None,
    returncode: int,
    stdout: str,
    phase: str,
    expected_case_id_sha256: Sequence[str] | None = None,
    negative_absence_allowlist: Mapping[str, str] | None = None,
    expected_count: int = 4,
) -> dict[str, Any]:
    """Score only complete, identity-bound pytest results for the named phase."""
    if phase not in {"pristine", "reference"}:
        return {"status": "INVALID_PHASE", "reason": "unknown verifier phase", "reward": None}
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
    if junit["tests"] != expected_count or junit["unique_testcases"] != expected_count:
        return {"status": "INVALID_TEST_COUNT", "reason": f"expected {expected_count} unique cases",
                "reward": None, "junit": junit, "console": console}

    expected_ids = set(FROZEN_CASE_ID_SHA256 if expected_case_id_sha256 is None
                       else expected_case_id_sha256)
    if (len(expected_ids) != expected_count or any(not _SHA256_RE.fullmatch(value) for value in expected_ids)
            or set(junit["case_id_sha256"]) != expected_ids):
        return {"status": "INVALID_TEST_IDENTITY", "reason": "testcase identities differ from frozen set",
                "reward": None, "junit": junit, "console": console}

    if negative_absence_allowlist is None:
        negative_absence_allowlist = (
            FROZEN_NEGATIVE_ABSENCE_ALLOWLIST if phase == "pristine" else {}
        )
    allowlist = _validated_allowlist(negative_absence_allowlist)
    if phase == "reference" and allowlist:
        return {"status": "INVALID_NEGATIVE_POLICY", "reason": "reference phase cannot carry negative exceptions",
                "reward": None, "junit": junit, "console": console}

    all_pass = junit["passed"] == expected_count and not junit["failures"]
    if all_pass and returncode == 0 and console["passed"] == expected_count and not console["failed"]:
        return {"status": "VALID_POSITIVE", "reason": "all frozen tests passed", "reward": "1",
                "junit": junit, "console": console}

    failures_are_task_negatives = (
        len(junit["failure_records"]) == expected_count
        and all(
            item["exception_type"] == "AssertionError"
            or (
                phase == "pristine"
                and item["exception_type"] == "FileNotFoundError"
                and item["case_id_sha256"] in allowlist
                and item["target_path_sha256"] == allowlist.get(item["case_id_sha256"])
            )
            for item in junit["failure_records"]
        )
    )
    if (phase == "pristine" and failures_are_task_negatives and returncode == 1
            and junit["failures"] == expected_count and not junit["passed"]
            and console["failed"] == expected_count and not console["passed"]):
        return {"status": "VALID_NEGATIVE", "reason": "all tests failed by task assertions or audited missing outputs",
                "reward": "0", "junit": junit, "console": console}
    return {"status": "INVALID_EXIT_OR_MIXED_RESULT",
            "reason": "exit code or outcome does not match the phase contract",
            "reward": None, "junit": junit, "console": console}


def validate_reward(text: str, *, expected: str) -> str:
    value = text.strip()
    if expected not in {"0", "1"} or value != expected:
        raise VerifierContractError(f"expected reward {expected}, observed {value!r}")
    return value
