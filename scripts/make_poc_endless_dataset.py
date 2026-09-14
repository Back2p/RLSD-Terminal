#!/usr/bin/env python3
"""Build a small selected-task Endless parquet and provenance sidecar."""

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


def load_specs(path: Path) -> dict[str, str]:
    specs: dict[str, str] = {}
    for line_number, line in enumerate(path.read_text(encoding="utf-8").splitlines(), 1):
        if not line.strip():
            continue
        record = json.loads(line)
        task_id = record.get("task_id")
        guideline = record.get("oracle_guideline")
        if not isinstance(task_id, str) or not isinstance(guideline, str) or not guideline.strip():
            raise ValueError(f"invalid oracle spec at {path}:{line_number}")
        if task_id in specs:
            raise ValueError(f"duplicate oracle spec: {task_id}")
        specs[task_id] = guideline.strip()
    return specs


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--task-root", type=Path, required=True)
    parser.add_argument("--oracle-specs", type=Path, required=True)
    parser.add_argument("--output-parquet", type=Path, required=True)
    parser.add_argument("--oracle-output", type=Path, required=True)
    parser.add_argument("--copies-per-task", type=int, default=1)
    parser.add_argument("--extra-copy-task-id", action="append", default=[])
    args = parser.parse_args()
    if args.copies_per_task < 1:
        raise ValueError("--copies-per-task must be positive")

    import datasets
    from generator.sample_solutions import SYSTEM_MESSAGE, USER_TEMPLATE

    specs = load_specs(args.oracle_specs)
    rows = []
    provenance = []
    for task_id in sorted(specs):
        task_dir = (args.task_root / task_id).resolve()
        task = json.loads((task_dir / "task.json").read_text(encoding="utf-8"))
        guideline = specs[task_id]
        prompt = [
            {"role": "system", "content": SYSTEM_MESSAGE},
            {"role": "user", "content": USER_TEMPLATE.format(task_description=task["description"])},
        ]
        row = {
            "data_source": "endless",
            "prompt": prompt,
            "env_class": "endless",
            "reward_spec": {"method": "rule", "ground_truth": str(task_dir)},
            "extra_info": {
                "task_dir": str(task_dir),
                "task_id": task_id,
                "max_time": 600,
                "max_output_length": 20000,
                "verbose": False,
                "oracle_guideline": guideline,
            },
        }
        copies = args.copies_per_task + sum(task_id == extra for extra in args.extra_copy_task_id)
        rows.extend(dict(row) for _ in range(copies))
        solution = task_dir / "solution" / "solve.sh"
        verifier = task_dir / "test_final_state.py"
        provenance.append(
            {
                "task_id": task_id,
                "oracle_guideline": guideline,
                "source_solution": str(solution),
                "source_solution_sha256": sha256(solution),
                "verifier_sha256": sha256(verifier),
                "teacher_only": True,
            }
        )

    args.output_parquet.parent.mkdir(parents=True, exist_ok=True)
    datasets.Dataset.from_list(rows).to_parquet(str(args.output_parquet))
    args.oracle_output.parent.mkdir(parents=True, exist_ok=True)
    args.oracle_output.write_text(
        "".join(json.dumps(record, sort_keys=True) + "\n" for record in provenance),
        encoding="utf-8",
    )

    # Guard the main leakage boundary at creation time: the public user prompt
    # must not contain privileged oracle text.
    for row in rows:
        prompt_text = "\n".join(message["content"] for message in row["prompt"])
        assert row["extra_info"]["oracle_guideline"] not in prompt_text
    print(json.dumps({"rows": len(rows), "tasks": len(provenance), "missing_oracle": 0}, sort_keys=True))


if __name__ == "__main__":
    main()
