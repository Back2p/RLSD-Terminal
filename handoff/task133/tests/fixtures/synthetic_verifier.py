from pathlib import Path


def test_synthetic_assertion_negative():
    assert Path("/home/user/synthetic-a.txt").is_file()


def test_synthetic_expected_missing_a():
    assert Path("/home/user/synthetic-a.txt").read_text() == "alpha\n"


def test_synthetic_expected_missing_b():
    assert Path("/home/user/synthetic-b.txt").read_text() == "beta\n"


def test_synthetic_another_assertion_negative():
    assert Path("/home/user/synthetic-b.txt").is_file()
