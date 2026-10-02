from __future__ import annotations

import json
import os
from pathlib import Path
import subprocess
import sys
import unittest


SCRIPT = Path(__file__).resolve().parents[1] / "scripts/r3_distributed_python_identity_probe.py"


class DistributedPythonIdentityProbeTests(unittest.TestCase):
    def test_probe_reports_exact_current_interpreter_without_model_runtime(self):
        environment = dict(os.environ, R3_EXPECTED_PYTHON=sys.executable)
        result = subprocess.run(
            [sys.executable, str(SCRIPT)],
            check=True,
            capture_output=True,
            text=True,
            env=environment,
        )
        payload = json.loads(result.stdout)
        self.assertEqual(payload["python_executable"], sys.executable)
        self.assertFalse(payload["torch_imported_in_worker"])
        self.assertEqual(payload["model_loads"], 0)
        self.assertEqual(payload["optimizer_updates"], 0)

    def test_probe_fails_on_interpreter_path_mismatch(self):
        environment = dict(os.environ, R3_EXPECTED_PYTHON="/different/python")
        result = subprocess.run(
            [sys.executable, str(SCRIPT)],
            capture_output=True,
            text=True,
            env=environment,
        )
        self.assertEqual(result.returncode, 2)
        self.assertEqual(json.loads(result.stdout)["python_executable"], sys.executable)


if __name__ == "__main__":
    unittest.main()
