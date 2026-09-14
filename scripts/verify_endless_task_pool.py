"""Run official Endless initial/final verifier checks for a staged task pool."""

from __future__ import annotations

import argparse
import json
import shlex
from pathlib import Path


def verify_task(task_dir: Path, read_timeout: float) -> dict:
    from generator.env import InteractiveContainerEnvironment

    task_dir = task_dir.resolve()
    solution = (task_dir / "solution/solve.sh").read_text(encoding="utf-8")
    env = InteractiveContainerEnvironment(
        container_sif_path=task_dir / "container.sif",
        initial_test_path=task_dir / "test_initial_state.py",
        final_test_path=task_dir / "test_final_state.py",
        def_path=task_dir / "container.def",
        max_actions=100,
        verbose=False,
        read_timeout=read_timeout,
    )
    result = {"task_id": task_dir.name, "initial": False, "solution": False, "final": False}
    try:
        result["initial"] = env.initialize(run_initial_tests=True)
        if not result["initial"]:
            return result
        result["solution"], result["solution_output"] = env.exec(
            f"bash -lc {shlex.quote(solution)}", timeout=read_timeout
        )
        result["final"], result["final_output"] = env.run_final_tests()
        return result
    finally:
        env.cleanup()


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--task-root", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--read-timeout", type=float, default=120.0)
    args = parser.parse_args()

    task_dirs = sorted(path for path in args.task_root.iterdir() if path.is_dir() and path.name.startswith("task_"))
    results = []
    for task_dir in task_dirs:
        print(f"VERIFY {task_dir.name}", flush=True)
        results.append(verify_task(task_dir, args.read_timeout))
        print(json.dumps(results[-1], sort_keys=True), flush=True)
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(results, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    failed = [row["task_id"] for row in results if not (row["initial"] and row["solution"] and row["final"])]
    print(json.dumps({"tasks": len(results), "failed": failed, "output": str(args.output)}, sort_keys=True))
    if failed:
        raise SystemExit(1)


if __name__ == "__main__":
    main()
