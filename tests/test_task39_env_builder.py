from __future__ import annotations

import hashlib
from pathlib import Path

from scripts.task39_build_eval_sifs import (
    BUILD_FLAGS,
    PIP_LOCK_LINE,
    apply_pip_lock_overlay,
    build_argv,
    tree_sha256,
)


def test_tree_hash_uses_relative_path_size_and_content(tmp_path: Path) -> None:
    (tmp_path / "a").write_bytes(b"one")
    (tmp_path / "nested").mkdir()
    (tmp_path / "nested" / "b").write_bytes(b"two")
    expected = hashlib.sha256()
    for relative, content in ((b"a", b"one"), (b"nested/b", b"two")):
        expected.update(len(relative).to_bytes(8, "big"))
        expected.update(relative)
        expected.update(len(content).to_bytes(8, "big"))
        expected.update(content)
    assert tree_sha256(tmp_path) == expected.hexdigest()


def test_pip_overlay_only_applies_to_locked_primary_task() -> None:
    original = "Bootstrap: localimage\nFrom: ./ubuntu_22.04.sif\n\n%post\n    apt-get update\n"
    rendered, diff = apply_pip_lock_overlay("task_000000_8c253e57", original)
    assert rendered.count(PIP_LOCK_LINE) == 1
    assert "%post\n" + PIP_LOCK_LINE in rendered
    assert "PIP_CONSTRAINT" in (diff or "")
    unchanged, no_diff = apply_pip_lock_overlay("task_000000_b4502202", original)
    assert unchanged == original
    assert no_diff is None


def test_pip_overlay_rejects_duplicate_or_missing_post_section() -> None:
    try:
        apply_pip_lock_overlay("task_000000_8c253e57", "%post\n" + PIP_LOCK_LINE)
    except RuntimeError as exc:
        assert "twice" in str(exc)
    else:
        raise AssertionError("duplicate pip overlay was accepted")
    try:
        apply_pip_lock_overlay("task_000000_8c253e57", "Bootstrap: localimage\n")
    except RuntimeError as exc:
        assert "%post" in str(exc)
    else:
        raise AssertionError("definition without %post was accepted")


def test_build_argv_never_runs_heldout_test_sections(tmp_path: Path) -> None:
    argv = build_argv(Path("/usr/bin/apptainer"), tmp_path / "x.sif", "container.def")
    assert argv[1] == "build"
    assert tuple(argv[2:6]) == BUILD_FLAGS
    assert "--notest" in argv

