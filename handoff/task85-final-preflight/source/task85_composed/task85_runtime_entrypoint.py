"""Task85 invocation shim that preserves the frozen Task83 runner source."""

from __future__ import annotations

import os
import sys
from pathlib import Path

from task85_runtime import install_task85_experiment_builder


def main() -> None:
    source_root = Path(__file__).resolve().parents[1]
    frozen_runner = Path(
        os.environ.get(
            "TASK85_TASK83_TRAIN_ENTRYPOINT",
            source_root / "task83_v2" / "n20_exec" / "turn_credit_pilot_train.py",
        )
    ).resolve()
    if not frozen_runner.is_file() or frozen_runner.name != "turn_credit_pilot_train.py":
        raise RuntimeError(f"Task85 cannot locate the frozen Task83 training entrypoint: {frozen_runner}")
    runner_dir = str(frozen_runner.parent)
    if runner_dir not in sys.path:
        sys.path.insert(0, runner_dir)

    # Import using the stable module name so Ray's local worker processes can
    # resolve the exact same module when the nested Task83 run function executes.
    import turn_credit_pilot_train as pilot_module

    if Path(pilot_module.__file__).resolve() != frozen_runner:
        raise RuntimeError("Task85 imported a different Task83 runner than the frozen path")
    install_task85_experiment_builder(pilot_module)
    pilot_module.main()


if __name__ == "__main__":
    main()
