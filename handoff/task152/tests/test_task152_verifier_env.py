from __future__ import annotations

import unittest

from handoff.task152.runtime.task152_docker_adapter import (
    FROZEN_VERIFIER_CONTAINER_ENV,
    Task152DockerError,
    _validate_verifier_container_env,
)


class Task152VerifierEnvironmentTests(unittest.TestCase):
    def test_frozen_task132_environment_is_accepted(self):
        _validate_verifier_container_env(list(FROZEN_VERIFIER_CONTAINER_ENV))

    def test_missing_or_conflicting_pythonpath_is_rejected(self):
        missing = [value for value in FROZEN_VERIFIER_CONTAINER_ENV
                   if not value.startswith("PYTHONPATH=")]
        with self.assertRaises(Task152DockerError):
            _validate_verifier_container_env(missing)

        conflicting = [*FROZEN_VERIFIER_CONTAINER_ENV, "PYTHONPATH=/unexpected"]
        with self.assertRaises(Task152DockerError):
            _validate_verifier_container_env(conflicting)


if __name__ == "__main__":
    unittest.main()
