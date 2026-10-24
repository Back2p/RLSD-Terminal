from scripts.task160_c_train_runner import _find_conflicting_training_processes


def test_task160_process_gate_ignores_current_run_once_process():
    listing = """\
  100 python scripts/task160_c_train_runner.py --run-once --expected-commit abc
  101 python scripts/turn_credit_pilot_train.py --resolved-config frozen.json
"""
    assert _find_conflicting_training_processes(
        listing, current_pid=100, ignored_pids={100, 50, 20}
    ) == [
        "python scripts/turn_credit_pilot_train.py --resolved-config frozen.json"
    ]


def test_task160_process_gate_ignores_ssh_shell_ancestors():
    listing = "  50 bash -c python scripts/task160_c_train_runner.py --run-once\n"
    assert _find_conflicting_training_processes(
        listing, current_pid=100, ignored_pids={100, 50}
    ) == []


def test_task160_process_gate_detects_other_run_once_process():
    listing = "  100 python scripts/task160_c_train_runner.py --run-once --expected-commit abc\n"
    assert _find_conflicting_training_processes(listing, current_pid=99) == [
        "python scripts/task160_c_train_runner.py --run-once --expected-commit abc"
    ]
