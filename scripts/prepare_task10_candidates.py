#!/usr/bin/env python3
"""Deterministically download and manifest a new official Endless task pool."""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import subprocess
import time
import urllib.request
from pathlib import Path


DATASET = "obiwan96/endless-terminals"
DEFAULT_ENDPOINT = "https://huggingface.co"
FILES = (
    "environment/container.def",
    "environment/Dockerfile",
    "environment/task.json",
    "environment/test_initial_state.py",
    "instruction.md",
    "solution/solve.sh",
    "task.toml",
    "tests/test.sh",
    "tests/test_final_state.py",
)
DEFAULT_PRIOR = (
    "task_000000_0033979a",
    "task_000000_003d339f",
    "task_000000_0063591c",
    "task_000000_0090c771",
    "task_000000_009a1afa",
    "task_000000_00ac916d",
    "task_000000_00b7d96d",
    "task_000000_00e67104",
    "task_000000_010b99da",
    "task_000000_010d25ed",
    "task_000000_010fa6d9",
    "task_000000_0119f5d7",
)


def sha256_bytes(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def hash_files(root: Path, relative_paths: tuple[str, ...]) -> str:
    digest = hashlib.sha256()
    for relative in relative_paths:
        data = (root / relative).read_bytes()
        digest.update(relative.encode("utf-8"))
        digest.update(b"\0")
        digest.update(data)
        digest.update(b"\0")
    return digest.hexdigest()


def fetch_bytes(url: str, timeout: int = 120) -> bytes:
    """Fetch through IPv4 when requested; some lab egress has broken IPv6."""
    if os.environ.get("RLSD_FORCE_IPV4") == "1":
        time.sleep(0.25)
        result = subprocess.run(
            [
                "curl",
                "-4",
                "-fsSL",
                "-A",
                "Mozilla/5.0",
                "--retry",
                "5",
                "--retry-all-errors",
                "--retry-delay",
                "2",
                "--max-time",
                str(timeout),
                url,
            ],
            check=True,
            stdout=subprocess.PIPE,
        )
        return result.stdout
    with urllib.request.urlopen(url, timeout=timeout) as response:
        return response.read()


def endpoint() -> str:
    return os.environ.get("HF_ENDPOINT", DEFAULT_ENDPOINT).rstrip("/")


def official_task_ids(revision: str) -> list[str]:
    url = (
        f"{endpoint()}/api/datasets/{DATASET}/tree/{revision}"
        "?recursive=false&expand=false&limit=1000"
    )
    entries = json.loads(fetch_bytes(url, timeout=60))
    return sorted(
        entry["path"]
        for entry in entries
        if entry.get("type") == "directory" and entry.get("path", "").startswith("task_")
    )


def download_file(dataset: str, revision: str, task_id: str, relative: str) -> bytes:
    url = f"{endpoint()}/datasets/{dataset}/resolve/{revision}/{task_id}/{relative}?download=true"
    return fetch_bytes(url, timeout=120)


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--output-root", type=Path, required=True)
    parser.add_argument("--manifest", type=Path, required=True)
    parser.add_argument("--count", type=int, default=24)
    parser.add_argument("--revision", default="26ecf78458e7f756e4d06780d5fbf3dd78e91815")
    parser.add_argument("--selection-salt", default="task10-v1")
    parser.add_argument("--exclude", action="append", default=[])
    args = parser.parse_args()
    if args.count < 1:
        raise ValueError("--count must be positive")

    excluded = set(DEFAULT_PRIOR) | set(args.exclude)
    task_ids = [task_id for task_id in official_task_ids(args.revision) if task_id not in excluded]
    ranked = sorted(
        task_ids,
        key=lambda task_id: hashlib.sha256(f"{args.selection_salt}:{task_id}".encode()).hexdigest(),
    )
    selected = ranked[: args.count]
    if len(selected) != args.count:
        raise RuntimeError(f"only found {len(selected)} candidate tasks")

    records = []
    for rank, task_id in enumerate(selected, start=1):
        task_root = args.output_root / task_id
        task_root.mkdir(parents=True, exist_ok=True)
        for relative in FILES:
            destination = task_root / relative
            destination.parent.mkdir(parents=True, exist_ok=True)
            data = download_file(DATASET, args.revision, task_id, relative)
            destination.write_bytes(data)
        records.append(
            {
                "task_id": task_id,
                "official_dataset": DATASET,
                "official_source_revision": args.revision,
                "download_endpoint": endpoint(),
                "official_source_path": f"{task_id}/",
                "candidate_selection_salt": args.selection_salt,
                "candidate_selection_rank": rank,
                "task_artifact_digest": hash_files(task_root, FILES),
                "reference_solution_sha256": sha256_bytes((task_root / "solution/solve.sh").read_bytes()),
                "verifier_artifact_digest": hash_files(
                    task_root,
                    ("environment/test_initial_state.py", "tests/test_final_state.py", "tests/test.sh"),
                ),
                "pre_rollout_exclusion_reason": None,
            }
        )

    args.manifest.parent.mkdir(parents=True, exist_ok=True)
    args.manifest.write_text(
        "".join(json.dumps(record, sort_keys=True) + "\n" for record in records), encoding="utf-8"
    )
    print(
        json.dumps(
            {
                "dataset": DATASET,
                "revision": args.revision,
                "excluded_prior_tasks": len(excluded),
                "candidate_tasks": len(records),
                "manifest": str(args.manifest.resolve()),
            },
            sort_keys=True,
        )
    )


if __name__ == "__main__":
    main()
