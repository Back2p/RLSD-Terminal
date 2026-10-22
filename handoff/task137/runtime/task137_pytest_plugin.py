"""Read-only pytest failure instrumentation for Task137.

The plugin records the actual exception class and Python traceback frame
metadata from pytest's call report. It never changes test outcomes.
"""

from __future__ import annotations

import hashlib
import json
import os
from pathlib import Path

import pytest

from task137_contract import pytest_trace_lineno_to_source_line as _normalize_trace_lineno


SCHEMA = "TASK137_PYTEST_CALL_REPORT_V1"


def _case_identity(item: pytest.Item) -> str:
    parts = item.nodeid.split("::")
    if len(parts) < 2 or any(not part for part in parts):
        raise RuntimeError("pytest item identity is not statically parseable")
    module = Path(parts[0]).stem
    classname = module + ("." + ".".join(parts[1:-1]) if len(parts) > 2 else "")
    return f"{classname}::{parts[-1]}"


def _append_record(record: dict[str, object]) -> None:
    target = os.environ.get("TASK137_FAILURE_EVIDENCE_FILE")
    if not target:
        raise RuntimeError("Task137 structured failure-evidence target is unset")
    payload = json.dumps(record, sort_keys=True, separators=(",", ":")).encode("utf-8") + b"\n"
    fd = os.open(target, os.O_WRONLY | os.O_APPEND)
    try:
        written = os.write(fd, payload)
        if written != len(payload):
            raise OSError("short write while recording pytest call report")
        os.fsync(fd)
    finally:
        os.close(fd)


@pytest.hookimpl(hookwrapper=True)
def pytest_runtest_makereport(item: pytest.Item, call: pytest.CallInfo[object]):
    outcome = yield
    report = outcome.get_result()
    if report.when != "call":
        return
    excinfo = call.excinfo
    frames: list[dict[str, object]] = []
    if excinfo is not None:
        for entry in excinfo.traceback:
            code = entry.frame.code
            filename = getattr(code, "path", None)
            function = getattr(code, "name", None)
            if filename is None or not isinstance(function, str) or not function:
                raise RuntimeError("pytest traceback frame lacks stable path/name metadata")
            frames.append({
                "filename": Path(str(filename)).as_posix(),
                "lineno": _normalize_trace_lineno(entry.lineno),
                "function": function,
            })
    identity = _case_identity(item)
    _append_record({
        "schema": SCHEMA,
        "case_id_sha256": hashlib.sha256(identity.encode("utf-8")).hexdigest(),
        "case_identity": identity,
        "test_function": item.name,
        "when": report.when,
        "outcome": report.outcome,
        "exception_type": excinfo.type.__name__ if excinfo is not None else None,
        "source_frames": frames,
    })
