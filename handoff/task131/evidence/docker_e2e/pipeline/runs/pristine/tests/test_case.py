from pathlib import Path

def test_case_0():
    assert False, 'synthetic expected negative'

def test_case_1():
    assert False, 'synthetic expected negative'

def test_case_2():
    Path('/home/user/task131-output-a.txt').read_text()

def test_case_3():
    Path('/home/user/task131-output-b.txt').read_text()
