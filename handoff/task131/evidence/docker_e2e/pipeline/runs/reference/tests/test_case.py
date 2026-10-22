from pathlib import Path

def test_case_0():
    assert Path('/home/user/task131-output-a.txt').read_text() == 'synthetic-a\n'

def test_case_1():
    assert Path('/home/user/task131-output-b.txt').read_text() == 'synthetic-b\n'

def test_case_2():
    assert Path('/home/user/task131-output-a.txt').is_file()

def test_case_3():
    assert Path('/home/user/task131-output-b.txt').is_file()
