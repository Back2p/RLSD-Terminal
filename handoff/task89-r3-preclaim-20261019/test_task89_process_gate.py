import importlib.util
from pathlib import Path
import unittest


RUNNER_PATH = Path(__file__).with_name("task89_execution_runner.py")
SPEC = importlib.util.spec_from_file_location("task89_execution_runner_test", RUNNER_PATH)
RUNNER = importlib.util.module_from_spec(SPEC)
assert SPEC is not None and SPEC.loader is not None
SPEC.loader.exec_module(RUNNER)


class ProcessGateTests(unittest.TestCase):
    def test_idle_tmux_and_docker_wrappers_are_reported_not_treated_as_services(self):
        lines = [
            "1297595 tmux tmux new-session -d -s aw_tb /path/start_agentworld_vllm.sh",
            "2046007 docker docker run --gpus all --name verl verlai/verl:vllm024.dev2",
        ]
        blocked, observed = RUNNER.classify_processes(lines, own_pid=999)
        self.assertEqual(blocked, [])
        self.assertEqual(observed, lines)

    def test_live_vllm_python_and_raylet_are_blocked(self):
        lines = [
            "120 python3 python3 -m vllm.entrypoints.openai.api_server --model /model",
            "121 raylet /opt/ray/raylet/raylet --node-ip-address=127.0.0.1",
        ]
        blocked, observed = RUNNER.classify_processes(lines, own_pid=999)
        self.assertEqual(blocked, lines)
        self.assertEqual(observed, [])

    def test_owned_worker_pid_is_not_self_blocked(self):
        lines = ["999 python3 python3 task89_execution_runner.py --mode worker"]
        blocked, observed = RUNNER.classify_processes(lines, own_pid=999)
        self.assertEqual(blocked, [])
        self.assertEqual(observed, [])


if __name__ == "__main__":
    unittest.main(verbosity=2)
