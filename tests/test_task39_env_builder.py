from __future__ import annotations

import hashlib
from pathlib import Path

from scripts.task39_build_eval_sifs import (
    BUILD_FLAGS,
    PIP_LOCK_LINE,
    ATTEMPT_ID_RE,
    apply_pip_lock_overlay,
    build_argv,
    pip_install_commands,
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


def test_pip_overlay_applies_to_every_declared_pip_installer() -> None:
    original = (
        "Bootstrap: localimage\nFrom: ./ubuntu_22.04.sif\n\n%post\n"
        "    pip3 install --no-cache-dir pytest\n"
    )
    rendered, diff = apply_pip_lock_overlay(
        "task_000000_b4502202", original, {"task_000000_b4502202"},
    )
    assert rendered.count(PIP_LOCK_LINE) == 1
    assert "%post\n" + PIP_LOCK_LINE in rendered
    assert "PIP_CONSTRAINT" in (diff or "")
    python_m_pip = "Bootstrap: localimage\n%post\n    python3 -m pip install pytest\n"
    rendered, diff = apply_pip_lock_overlay(
        "task_000000_8c253e57", python_m_pip, {"task_000000_8c253e57"},
    )
    assert rendered.count(PIP_LOCK_LINE) == 1
    assert diff is not None
    no_pip = "Bootstrap: localimage\n%post\n    apt-get update\n"
    unchanged, no_diff = apply_pip_lock_overlay("task_000000_clean", no_pip, set())
    assert unchanged == no_pip
    assert no_diff is None


def test_pip_install_command_detection_covers_supported_invocations() -> None:
    definition = """%post
    pip install a
    pip3.10 install b
    python -m pip install c
    python3 -m pip install d
    uv pip install e
"""
    assert len(pip_install_commands(definition)) == 5


def test_pip_overlay_fails_closed_on_lock_coverage_mismatch() -> None:
    pip_def = "%post\n    pip3 install pytest\n"
    clean_def = "%post\n    apt-get update\n"
    for task_id, source_def, expected in (
        ("task_000000_new", pip_def, set()),
        ("task_000000_new", clean_def, {"task_000000_new"}),
    ):
        try:
            apply_pip_lock_overlay(task_id, source_def, expected)
        except RuntimeError as exc:
            assert "coverage mismatch" in str(exc)
        else:
            raise AssertionError("mismatched PyPI lock coverage was accepted")


def test_pip_overlay_rejects_duplicate_or_missing_post_section() -> None:
    try:
        apply_pip_lock_overlay(
            "task_000000_8c253e57", "%post\n" + PIP_LOCK_LINE + "    pip3 install pytest\n",
            {"task_000000_8c253e57"},
        )
    except RuntimeError as exc:
        assert "twice" in str(exc)
    else:
        raise AssertionError("duplicate pip overlay was accepted")
    try:
        apply_pip_lock_overlay(
            "task_000000_8c253e57", "Bootstrap: localimage\npip3 install pytest\n",
            {"task_000000_8c253e57"},
        )
    except RuntimeError as exc:
        assert "%post" in str(exc)
    else:
        raise AssertionError("definition without %post was accepted")


def test_build_argv_never_runs_heldout_test_sections(tmp_path: Path) -> None:
    argv = build_argv(Path("/usr/bin/apptainer"), tmp_path / "x.sif", "container.def")
    assert argv[1] == "build"
    assert tuple(argv[2:6]) == BUILD_FLAGS
    assert "--notest" in argv


def test_attempt_id_rejects_path_components() -> None:
    assert ATTEMPT_ID_RE.fullmatch("locked_v2")
    assert not ATTEMPT_ID_RE.fullmatch("../locked_v2")

