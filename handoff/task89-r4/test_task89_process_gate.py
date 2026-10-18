import importlib.util
from pathlib import Path
import unittest
from datetime import datetime, timezone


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

    def test_task88_worker_plan_requires_logical_arm_b(self):
        plan = {
            "schema": "task89-m3-low-lr-grpo-one-shot-plan-v1",
            "arm": "B",
            "run_root": "/task89/run",
            "claim_path": "/task89/claim",
            "config_path": "/task89/config.json",
            "parent_environment": {},
            "plan_sha256": "a" * 64,
        }
        RUNNER.validate_worker_plan(plan)
        plan.pop("arm")
        with self.assertRaisesRegex(RUNNER.Task89Error, "arm"):
            RUNNER.validate_worker_plan(plan)

    def test_dispatch_deadline_is_fail_closed_at_boundary(self):
        deadline = RUNNER.DISPATCH_DEADLINE_UTC
        self.assertEqual(
            RUNNER.require_before_dispatch_deadline(datetime(2026, 10, 19, 17, 59, 59, tzinfo=timezone.utc)),
            "2026-10-19T17:59:59+00:00",
        )
        with self.assertRaisesRegex(RUNNER.Task89Error, "deadline passed"):
            RUNNER.require_before_dispatch_deadline(deadline)


if __name__ == "__main__":
    unittest.main(verbosity=2)
