from __future__ import annotations

import json
import subprocess
import unittest
from unittest.mock import patch

from handoff.task152.runtime.task152_docker_adapter import (
    IMAGE_ID,
    TASK_ID,
    Task152DockerAdapter,
    Task152DockerError,
)


def completed(args, returncode=0, stdout="", stderr=""):
    return subprocess.CompletedProcess(args, returncode, stdout, stderr)


class Task152DockerCleanupTests(unittest.TestCase):
    def make_adapter(self) -> Task152DockerAdapter:
        adapter = Task152DockerAdapter(config={
            "task_id": TASK_ID,
            "image_id": IMAGE_ID,
            "task_source": "/tmp/task152-source",
            "tests_path": "/tmp/task152-source/tests",
            "runtime_path": "/tmp/task152-runtime",
            "dependencies_path": "/tmp/task152-deps",
            "evidence_path": "/tmp/task152-evidence",
            "logs_path": "/tmp/task152-logs",
            "run_id": "run-test",
        })
        return adapter

    def test_close_waits_for_owned_auto_remove_race(self):
        adapter = self.make_adapter()
        labels = {
            "org.rlsd.task152": "engineering-canary",
            "org.rlsd.task152.run_id": adapter.run_id,
        }
        row = {
            "Name": f"/{adapter.container_name}",
            "Config": {"Labels": labels},
            "State": {"Running": True},
        }
        stopped_row = {**row, "State": {"Running": False}}
        inspect_responses = iter((
            completed([], stdout=json.dumps([row])),
            completed([], stdout=json.dumps([stopped_row])),
            completed([], returncode=1, stderr="Error: No such object"),
            completed([], returncode=1, stderr="Error: No such object"),
        ))
        calls = []

        def run(argv, *, timeout=30.0):
            calls.append(list(argv))
            if argv[1:3] == ["container", "inspect"]:
                return next(inspect_responses)
            if argv[1] == "stop":
                return completed(argv)
            if argv[1:3] == ["container", "ls"]:
                return completed(argv, stdout="")
            raise AssertionError(f"unexpected Docker command: {argv[1:3]}")

        with patch.object(adapter, "_run", side_effect=run), \
                patch.object(adapter, "_check_space", return_value=50 * 1024**3), \
                patch("handoff.task152.runtime.task152_docker_adapter.time.sleep"):
            adapter.close()

        self.assertEqual(adapter.cleanup_status, "OWNED_CONTAINER_ABSENT")
        self.assertTrue(adapter.closed)
        self.assertTrue(any(call[1] == "stop" for call in calls))
        self.assertFalse(any(call[1] == "rm" for call in calls))

    def test_close_refuses_container_without_exact_ownership(self):
        adapter = self.make_adapter()
        foreign = {
            "Name": f"/{adapter.container_name}",
            "Config": {"Labels": {"org.rlsd.task152": "other"}},
            "State": {"Running": True},
        }
        calls = []

        def run(argv, *, timeout=30.0):
            calls.append(list(argv))
            return completed(argv, stdout=json.dumps([foreign]))

        with patch.object(adapter, "_run", side_effect=run):
            with self.assertRaises(Task152DockerError):
                adapter.close()

        self.assertFalse(any(call[1] in {"stop", "rm"} for call in calls))


if __name__ == "__main__":
    unittest.main()
