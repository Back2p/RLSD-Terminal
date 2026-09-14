"""Create a one-row Endless parquet and teacher-only oracle sidecar."""

from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path


def sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--task-dir", type=Path, required=True)
    parser.add_argument("--reference-solution", type=Path, required=True)
    parser.add_argument("--copies", type=int, default=1)
    parser.add_argument("--output-parquet", type=Path, required=True)
    parser.add_argument("--oracle-output", type=Path, required=True)
    args = parser.parse_args()

    import datasets

    task_dir = args.task_dir.resolve()
    task = json.loads((task_dir / "task.json").read_text(encoding="utf-8"))
    description = task["description"]

    # Keep the public student prompt exactly the Endless task description.
    from generator.sample_solutions import SYSTEM_MESSAGE, USER_TEMPLATE

    task_id = task.get("name") or task_dir.name
    oracle_guideline = (
        "Create the required deployment directory, write the exact requested "
        "configuration and manifest contents, then inspect both files to verify "
        "the byte-exact final state."
    )
    if args.copies < 1:
        raise ValueError("--copies must be positive")
    row = {
        "data_source": "endless",
        "prompt": [
            {"role": "system", "content": SYSTEM_MESSAGE},
            {"role": "user", "content": USER_TEMPLATE.format(task_description=description)},
        ],
        "env_class": "endless",
        "reward_spec": {"method": "rule", "ground_truth": str(task_dir)},
        "extra_info": {
            "task_dir": str(task_dir),
            "task_id": task_id,
            "max_time": 120,
            "max_output_length": 4000,
            "verbose": False,
            "oracle_guideline": oracle_guideline,
        },
    }
    args.output_parquet.parent.mkdir(parents=True, exist_ok=True)
    datasets.Dataset.from_list([dict(row) for _ in range(args.copies)]).to_parquet(str(args.output_parquet))

    args.oracle_output.parent.mkdir(parents=True, exist_ok=True)
    oracle_record = {
        "task_id": task_id,
        "task_dir": str(task_dir),
        "oracle_guideline": oracle_guideline,
        "source_solution": str(args.reference_solution.resolve()),
        "source_solution_sha256": sha256(args.reference_solution.resolve()),
        "verifier_sha256": sha256(task_dir / "test_final_state.py"),
        "teacher_only": True,
    }
    args.oracle_output.write_text(json.dumps(oracle_record) + "\n", encoding="utf-8")
    print(json.dumps({"task_id": task_id, "copies": args.copies, "parquet": str(args.output_parquet), "oracle": str(args.oracle_output)}))


if __name__ == "__main__":
    main()
