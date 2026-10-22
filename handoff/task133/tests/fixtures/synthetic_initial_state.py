from pathlib import Path


def test_synthetic_home_exists():
    assert Path("/home/user").is_dir()


def test_synthetic_python_runs():
    import sys
    assert sys.version_info.major == 3
