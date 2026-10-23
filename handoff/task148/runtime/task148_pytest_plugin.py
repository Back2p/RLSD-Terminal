"""Read-only pytest instrumentation; paths are emitted only as hashes."""
from __future__ import annotations

import hashlib
import json
import os
from pathlib import Path, PurePosixPath

import pytest

from task148_contract import SCHEMA, case_key


def _case_map() -> dict[str, str]:
    path = Path(os.environ["TASK148_CASE_MAP_PATH"])
    value = json.loads(path.read_text(encoding="utf-8"))
    mapping = value.get("case_map")
    if not isinstance(mapping, dict) or not mapping:
        raise RuntimeError("Task148 frozen case map is missing")
    return mapping


def _append(record: dict[str, object]) -> None:
    target = os.environ.get("TASK148_CALL_REPORT_PATH")
    if not target:
        raise RuntimeError("Task148 call-report destination is unset")
    raw = json.dumps(record, sort_keys=True, separators=(",", ":")).encode() + b"\n"
    fd = os.open(target, os.O_WRONLY | os.O_APPEND)
    try:
        if os.write(fd, raw) != len(raw):
            raise OSError("short Task148 call-report write")
        os.fsync(fd)
    finally:
        os.close(fd)


def _exception_path_sha(excinfo) -> str | None:
    if excinfo is None or excinfo.type.__name__ != "FileNotFoundError":
        return None
    filename = getattr(excinfo.value, "filename", None)
    if not isinstance(filename, (str, bytes)):
        return None
    if isinstance(filename, bytes):
        filename = os.fsdecode(filename)
    candidate = PurePosixPath(filename)
    normalized = str(candidate if candidate.is_absolute() else PurePosixPath("/home/user") / candidate)
    return hashlib.sha256(normalized.encode("utf-8")).hexdigest()


def _parameter_ordinal(item: pytest.Item) -> int | None:
    """Return the frozen ordinal for one declared parameter set.

    Pytest stores one index per argument name in ``callspec.indices``. A
    single parametrized row with multiple arguments therefore has multiple
    entries, all carrying the same row ordinal. Stacked ``parametrize``
    decorators create a Cartesian product with different per-axis indices;
    the frozen Task144 policy does not encode that shape, so fail closed.
    """
    callspec = getattr(item, "callspec", None)
    indices = getattr(callspec, "indices", {})
    if not indices:
        return None
    id_parts = getattr(callspec, "_idlist", None)
    if not isinstance(id_parts, (list, tuple)) or len(id_parts) != 1:
        raise RuntimeError(
            "Task148 frozen testcase policy cannot represent stacked parameter sets"
        )
    values = tuple(indices.values())
    if any(type(value) is not int for value in values):
        raise RuntimeError("Task148 pytest parameter ordinal is not an integer")
    if len(set(values)) != 1:
        raise RuntimeError(
            "Task148 frozen testcase policy cannot represent Cartesian parameter axes"
        )
    return values[0]


@pytest.hookimpl(hookwrapper=True)
def pytest_runtest_makereport(item: pytest.Item, call: pytest.CallInfo[object]):
    outcome = yield
    report = outcome.get_result()
    if report.when != "call":
        return
    original = getattr(item, "originalname", item.name)
    function_id = hashlib.sha256(str(original).encode("utf-8")).hexdigest()
    ordinal = _parameter_ordinal(item)
    frozen_id = _case_map().get(case_key(function_id, ordinal))
    if not isinstance(frozen_id, str):
        raise RuntimeError("collected pytest case is absent from frozen Task144 policy")
    module = Path(item.nodeid.split("::", 1)[0]).stem
    identity = f"{module}::{item.name}"
    excinfo = call.excinfo
    frames: list[dict[str, object]] = []
    if excinfo is not None:
        for entry in excinfo.traceback:
            code = entry.frame.code
            filename = getattr(code, "path", None)
            function = getattr(code, "name", None)
            if filename is None or not isinstance(function, str) or not function:
                raise RuntimeError("Task148 traceback frame lacks stable source metadata")
            frames.append({"filename": Path(str(filename)).as_posix(),
                           "lineno": int(entry.lineno) + 1, "function": function})
    _append({
        "schema": SCHEMA,
        "policy_case_id_sha256": frozen_id,
        "junit_case_id_sha256": hashlib.sha256(identity.encode("utf-8")).hexdigest(),
        "case_identity": identity,
        "test_function": str(original),
        "parameter_ordinal": ordinal,
        "when": report.when,
        "outcome": report.outcome,
        "exception_type": excinfo.type.__name__ if excinfo is not None else None,
        "exception_path_sha256": _exception_path_sha(excinfo),
        "source_frames": frames,
    })
