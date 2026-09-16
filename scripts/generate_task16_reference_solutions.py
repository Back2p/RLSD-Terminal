#!/usr/bin/env python3
"""Create verifier-only reference solutions for fresh Task 16 candidates."""

from __future__ import annotations

import argparse
import json
import re
from pathlib import Path

from openai import OpenAI


SYSTEM = """You write a bash reference solution for an Endless Linux task.
Use the public task description and privileged official truth to make the
initially prepared container satisfy the final verifier. Output only the bash
script body, without Markdown fences or explanations. Do not use sudo or
network access. The script may create files, edit files, run local commands,
and configure only the task's stated paths. It must be idempotent."""


def clean_script(text: str) -> str:
    text = text.strip()
    match = re.search(r"```(?:bash|sh|shell)?\s*(.*?)```", text, re.DOTALL | re.IGNORECASE)
    if match:
        text = match.group(1).strip()
    if not text.startswith("#!"):
        text = "#!/usr/bin/env bash\nset -euo pipefail\n" + text
    return text.rstrip() + "\n"


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--task-root", type=Path, required=True)
    parser.add_argument("--model", required=True)
    parser.add_argument("--base-url", default="http://127.0.0.1:8000/v1")
    parser.add_argument("--max-tokens", type=int, default=2048)
    args = parser.parse_args()
    client = OpenAI(base_url=args.base_url, api_key="nokey")
    for task_dir in sorted(args.task_root.glob("task_*")):
        if not task_dir.is_dir():
            continue
        task = json.loads((task_dir / "task.json").read_text(encoding="utf-8"))
        prompt = (
            "PUBLIC TASK DESCRIPTION:\n" + task["description"] +
            "\n\nOFFICIAL PRIVILEGED TRUTH:\n" + task["truth"]
        )
        response = client.chat.completions.create(
            model=args.model,
            messages=[
                {"role": "system", "content": SYSTEM},
                {"role": "user", "content": prompt},
            ],
            temperature=0.0,
            max_tokens=args.max_tokens,
            extra_body={"chat_template_kwargs": {"enable_thinking": False}},
        )
        solution_dir = task_dir / "solution"
        solution_dir.mkdir(parents=True, exist_ok=True)
        solution = clean_script(response.choices[0].message.content)
        path = solution_dir / "solve.sh"
        path.write_text(solution, encoding="utf-8")
        path.chmod(0o755)
        print(json.dumps({"task_id": task_dir.name, "bytes": len(solution)}, sort_keys=True), flush=True)


if __name__ == "__main__":
    main()
