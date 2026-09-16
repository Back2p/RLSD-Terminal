#!/usr/bin/env python3
"""Generate a fresh Endless candidate pool with thinking disabled.

The checked-in upstream generator assumes an OpenAI-compatible server and
does not pass Qwen3's ``enable_thinking`` switch.  This project-local wrapper
reuses its task/test/Apptainer templates while making that runtime detail
explicit.  It writes only the generated candidate bundle; container builds
and verifier validation are separate gates.
"""

from __future__ import annotations

import argparse
from concurrent.futures import ThreadPoolExecutor, as_completed
import json
from pathlib import Path
from typing import Any

from openai import OpenAI


SAFE_PROMPTS = [
    "Create and validate a deterministic CSV report from files under /home/user/data. Use only regular files and exact text content; do not require root, network, clocks, services, or ownership checks.",
    "Organize Markdown notes under /home/user/docs and write a deterministic index file. Use only regular files, directories, and exact text content; do not require root, network, clocks, services, or ownership checks.",
    "Compute SHA256 checksums for a small prepared file set under /home/user/checksums and write a deterministic manifest. Use only regular files and exact text content; do not require root, network, clocks, services, or ownership checks.",
    "Create a deterministic tar.gz backup of prepared files under /home/user/backup and write a plain-text manifest. Use only regular files and exact text content; do not require root, network, clocks, services, or ownership checks.",
    "Transform a prepared JSON records file under /home/user/data into an exact line-oriented report. Use only regular files and exact text content; do not require root, network, clocks, services, or ownership checks.",
    "Create a small shell script and configuration file under /home/user/tools with exact deterministic contents and a validation report. Use only regular files and exact text content; do not require root, network, clocks, services, or ownership checks.",
    "Filter a prepared log file under /home/user/logs into an exact summary file. Use only regular files and exact text content; do not require root, network, clocks, services, or ownership checks.",
    "Convert a prepared TSV file under /home/user/data into an exact CSV file and write a count report. Use only regular files and exact text content; do not require root, network, clocks, services, or ownership checks.",
]


def make_chat_completion_batch(base_url: str):
    def chat_completion_batch(
        messages: list[list[dict[str, str]]],
        model: str | None = None,
        temperature: float = 0.0,
        max_tokens: int = 1024,
        num_completions: int = 1,
        max_concurrency: int = 4,
        show_progress: bool = False,
    ) -> list[Any]:
        del show_progress
        client = OpenAI(base_url=base_url, api_key="nokey")

        def one(item: tuple[int, list[dict[str, str]]]):
            index, prompt = item
            for attempt in range(4):
                try:
                    return index, client.chat.completions.create(
                        model=model,
                        messages=prompt,
                        temperature=temperature,
                        max_tokens=max_tokens,
                        n=num_completions,
                        extra_body={"chat_template_kwargs": {"enable_thinking": False}},
                    )
                except Exception:
                    if attempt == 3:
                        return index, None
            return index, None

        result: list[Any] = [None] * len(messages)
        with ThreadPoolExecutor(max_workers=max(1, min(max_concurrency, len(messages)))) as pool:
            futures = [pool.submit(one, item) for item in enumerate(messages)]
            for future in as_completed(futures):
                index, response = future.result()
                result[index] = response
        return result

    return chat_completion_batch


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--upstream-root", type=Path, required=True)
    parser.add_argument("--output-root", type=Path, required=True)
    parser.add_argument("--model", required=True)
    parser.add_argument("--num-tasks", type=int, default=24)
    parser.add_argument("--batch-size", type=int, default=8)
    parser.add_argument("--max-concurrency", type=int, default=4)
    parser.add_argument("--max-tokens", type=int, default=1536)
    parser.add_argument("--max-attempts", type=int, default=8)
    parser.add_argument("--base-url", default="http://127.0.0.1:8000/v1")
    parser.add_argument("--safe-prompts", action="store_true")
    args = parser.parse_args()

    import sys

    sys.path.insert(0, str(args.upstream_root.resolve()))
    import generator.task_template_gen as task_template_gen
    import generator.initial_state_test_gen as initial_state_test_gen
    import generator.completion_test_gen as completion_test_gen
    import generator.apptainer_def_gen as apptainer_def_gen
    import generator as generator_module
    from generate_tasks import _format_task_dir, _save_task_bundle

    batch_call = make_chat_completion_batch(args.base_url)
    # Some upstream generators import this symbol from the package at call
    # time (rather than retaining the module-local binding). Patch both
    # locations so every generation stage uses the explicit Qwen3
    # ``enable_thinking=False`` request.
    generator_module.chat_completion_batch = batch_call
    for module in (task_template_gen, initial_state_test_gen, completion_test_gen, apptainer_def_gen):
        module.chat_completion_batch = batch_call
    if args.safe_prompts:
        counter = {"value": 0}

        def safe_user_msg() -> str:
            prompt = SAFE_PROMPTS[counter["value"] % len(SAFE_PROMPTS)]
            counter["value"] += 1
            return prompt

        task_template_gen.random_user_msg = safe_user_msg
        initial_state_test_gen.SYSTEM_MSG += """
HARD CONSTRAINT FOR THIS CANDIDATE POOL:
The initial-state test runs before the student solution. It must assert only
prepared input files/directories and their exact contents. It must not assert
that any output/report/summary/converted/backup file exists, must not require
root or a particular uid/gid, and must not inspect clocks, services, network,
ownership, or permissions whose os.stat result includes file-type bits.
"""
        completion_test_gen.SYSTEM_MSG += """
HARD CONSTRAINT FOR THIS CANDIDATE POOL:
The final-state test runs after the student solution. Use deterministic regular
files and exact text content only. Do not require root, network, clocks,
services, ownership, or platform-specific packages.
"""

    args.output_root.mkdir(parents=True, exist_ok=True)
    saved: list[str] = []
    attempts = 0
    batch_size = max(1, args.batch_size)
    while len(saved) < args.num_tasks:
        attempts += 1
        if attempts > args.max_attempts:
            raise RuntimeError(
                f"fixed generation recipe produced only {len(saved)}/{args.num_tasks} "
                f"candidates after {args.max_attempts} attempts"
            )
        batch_count = min(batch_size, args.num_tasks - len(saved))
        templates = task_template_gen.generate_templates_batch(
            batch_count,
            model=args.model,
            temperature=1.0,
            max_tokens=args.max_tokens,
            max_concurrency=args.max_concurrency,
        )
        descriptions = [row["description"].strip() for row in templates if row.get("description", "").strip()]
        truths = [row["truth"].strip() for row in templates if row.get("description", "").strip()]
        if not descriptions:
            continue
        init_tests = initial_state_test_gen.generate_test_templates_batch(
            list(zip(descriptions, truths)),
            model=args.model,
            temperature=0.6,
            max_tokens=args.max_tokens,
            max_concurrency=args.max_concurrency,
        )
        kept = [(d, t, init) for d, t, init in zip(descriptions, truths, init_tests) if init]
        if not kept:
            continue
        descriptions, truths, init_tests = map(list, zip(*kept))
        final_tests = completion_test_gen.generate_test_templates_batch(
            list(zip(descriptions, truths, init_tests)),
            model=args.model,
            temperature=0.6,
            max_tokens=args.max_tokens,
            max_concurrency=args.max_concurrency,
        )
        kept = [(d, t, init, final) for d, t, init, final in zip(descriptions, truths, init_tests, final_tests) if final]
        if not kept:
            continue
        descriptions, truths, init_tests, final_tests = map(list, zip(*kept))
        # The upstream iterator also builds a temporary image with the
        # process-wide ``apptainer`` command.  That is intentionally not used
        # here: Task 16 requires the project-owned userspace helper, and the
        # build/verifier gate is run explicitly after candidate reservation.
        def_messages = []
        for description, truth, init_test in zip(descriptions, truths, init_tests):
            prompt = apptainer_def_gen.BASE_USER_TEMPLATE.format(
                task_description=description,
                truth=truth,
                test_py=init_test,
                failures="None yet",
            )
            def_messages.append([
                {"role": "system", "content": apptainer_def_gen.SYSTEM_MSG},
                {"role": "user", "content": prompt},
            ])
        raw_defs = batch_call(
            def_messages,
            model=args.model,
            temperature=0.6,
            max_tokens=args.max_tokens,
            num_completions=1,
            max_concurrency=args.max_concurrency,
        )
        defs = []
        for response in raw_defs:
            if response is None:
                defs.append(None)
                continue
            try:
                defs.append(apptainer_def_gen.parse_def_template(response.choices[0].message.content))
            except Exception:
                defs.append(None)
        for description, truth, init_test, final_test, def_text in zip(
            descriptions, truths, init_tests, final_tests, defs
        ):
            if not def_text:
                continue
            task_dir = _format_task_dir(args.output_root, idx=0)
            if task_dir.name in saved:
                continue
            task_obj = {"description": description, "truth": truth, "name": task_dir.name}
            _save_task_bundle(task_dir, task_obj, init_test, def_text, final_test, summary={})
            saved.append(task_dir.name)

    if len(saved) != args.num_tasks:
        raise AssertionError(f"expected exactly {args.num_tasks} saved candidates, got {len(saved)}")

    manifest = {
        "status": "GENERATED_CANDIDATES",
        "model": args.model,
        "upstream_root": str(args.upstream_root.resolve()),
        "requested": args.num_tasks,
        "saved_task_ids": saved,
    }
    (args.output_root / "generation_manifest.json").write_text(
        json.dumps(manifest, indent=2, sort_keys=True) + "\n", encoding="utf-8"
    )
    print(json.dumps({"status": manifest["status"], "saved": len(saved)}, sort_keys=True))


if __name__ == "__main__":
    main()
