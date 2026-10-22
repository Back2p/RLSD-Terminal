"""Strictly recognize the frozen four-test Verifier's final pytest summary."""

from __future__ import annotations

import re


_SUMMARY_LINE = re.compile(r"^=+\s+(.*?)\s+=+$")
_SUMMARY_BODY = re.compile(
    r"^(?P<count>[0-9]+) (?P<kind>passed|failed)"
    r"(?:, (?P<warnings>[0-9]+) warnings?)?"
    r" in (?P<seconds>[0-9]+(?:\.[0-9]+)?)s$"
)


class VerifierContractError(ValueError):
    pass


def parse_pytest_summary(text: str, *, expected_count: int, expected_kind: str) -> dict[str, int | str | float]:
    """Accept one exact pytest result line, allowing only an optional warning count.

    Extra result classes (skipped, errors, xfailed, etc.), multiple summaries,
    wrong counts, missing duration, or malformed output fail closed.
    """
    if expected_kind not in {"passed", "failed"}:
        raise ValueError("expected_kind must be passed or failed")
    candidates: list[str] = []
    for line in text.splitlines():
        match = _SUMMARY_LINE.fullmatch(line.strip())
        if match:
            candidates.append(match.group(1))
    if len(candidates) != 1:
        raise VerifierContractError(
            f"expected exactly one pytest summary line, found {len(candidates)}"
        )
    match = _SUMMARY_BODY.fullmatch(candidates[0])
    if not match:
        raise VerifierContractError("pytest summary contains an unexpected result form")
    count = int(match.group("count"))
    kind = match.group("kind")
    if count != expected_count or kind != expected_kind:
        raise VerifierContractError(
            f"expected {expected_count} {expected_kind}, observed {count} {kind}"
        )
    return {
        "count": count,
        "kind": kind,
        "warnings": int(match.group("warnings") or 0),
        "duration_seconds": float(match.group("seconds")),
    }


def validate_reward(text: str, *, expected: str) -> str:
    value = text.strip()
    if expected not in {"0", "1"} or value != expected:
        raise VerifierContractError(f"expected reward {expected}, observed {value!r}")
    return value
