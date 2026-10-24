from __future__ import annotations

import os

from scripts.turn_credit_pilot_train import _task86_git_subprocess_env


def test_git_child_environment_removes_only_apptainer_helper_lib(tmp_path):
    helper = tmp_path / "apptainer-helper"
    helper_lib = helper / "utils" / "lib"
    helper_lib.mkdir(parents=True)
    other_a = tmp_path / "system-libs"
    other_b = tmp_path / "cuda-libs"
    original = os.pathsep.join((str(other_a), f"{helper_lib}/", str(other_b)))
    base_env = {"LD_LIBRARY_PATH": original, "PATH": "/usr/bin:/bin"}
    task86 = {"training_runtime": {"apptainer_helper_root": str(helper)}}

    git_env = _task86_git_subprocess_env(task86, base_env=base_env)

    assert git_env["LD_LIBRARY_PATH"] == os.pathsep.join((str(other_a), str(other_b)))
    assert git_env["PATH"] == base_env["PATH"]
    assert base_env["LD_LIBRARY_PATH"] == original


def test_git_child_environment_unsets_library_path_if_helper_was_only_entry(tmp_path):
    helper = tmp_path / "apptainer-helper"
    helper_lib = helper / "utils" / "lib"
    helper_lib.mkdir(parents=True)
    base_env = {"LD_LIBRARY_PATH": str(helper_lib)}
    task86 = {"training_runtime": {"apptainer_helper_root": str(helper)}}

    git_env = _task86_git_subprocess_env(task86, base_env=base_env)

    assert "LD_LIBRARY_PATH" not in git_env
    assert base_env["LD_LIBRARY_PATH"] == str(helper_lib)
