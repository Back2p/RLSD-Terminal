def test_initial_path_is_rooted():
    from pathlib import Path
    assert Path('/home/user').is_dir()

def test_logs_directory_is_present():
    from pathlib import Path
    assert Path('/home/user/logs').is_dir()

def test_synthetic_runtime_is_python():
    import sys
    assert sys.version_info.major == 3
