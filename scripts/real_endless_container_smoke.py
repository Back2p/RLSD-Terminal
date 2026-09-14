"""Run the staged task through the real Endless Apptainer environment."""

from __future__ import annotations

import argparse
import json
from pathlib import Path


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--task-dir", type=Path, required=True)
    args = parser.parse_args()

    from generator.env import InteractiveContainerEnvironment

    task = args.task_dir.resolve()
    env = InteractiveContainerEnvironment(
        container_sif_path=task / "container.sif",
        initial_test_path=task / "test_initial_state.py",
        final_test_path=task / "test_final_state.py",
        def_path=task / "container.def",
        verbose=True,
        read_timeout=20.0,
    )
    result = {"initial": False, "command": False, "final": False}
    try:
        result["initial"] = env.initialize(run_initial_tests=True)
        if not result["initial"]:
            raise RuntimeError("staged Endless initial verifier failed")
        command = (
            "mkdir -p /home/user/deployment && "
            "printf 'SERVICE_NAME=inventory-api\\nIMAGE_TAG=v1.4.0\\nREPLICAS=3\\nPORT=8080\\n' "
            "> /home/user/deployment/service_release.conf && "
            "printf 'service_release.conf:READY\\n' > /home/user/deployment/release_manifest.log"
        )
        result["command"], command_output = env.exec(command)
        result["final"], final_output = env.run_final_tests()
        print(json.dumps({**result, "command_output": command_output, "final_output": final_output}))
        if not result["command"] or not result["final"]:
            raise RuntimeError("staged Endless final verifier failed")
    finally:
        env.cleanup()


if __name__ == "__main__":
    main()
