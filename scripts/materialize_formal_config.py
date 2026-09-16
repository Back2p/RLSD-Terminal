#!/usr/bin/env python3
"""Resolve one formal condition/seed config without changing science fields."""

from __future__ import annotations

import argparse
import json
from pathlib import Path


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--template", type=Path, required=True)
    parser.add_argument("--condition", choices=("baseline", "rlsd"), required=True)
    parser.add_argument("--seed", type=int, required=True)
    parser.add_argument("--run-root", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()

    config = json.loads(args.template.read_text(encoding="utf-8"))
    trainer = config["trainer"]
    rlsd = trainer["terminal_rlsd"]
    trainer["seed"] = args.seed
    trainer["run_name"] = f"formal_poc_v1_{args.condition}_seed_{args.seed}"
    trainer["ckpt_path"] = str((args.run_root / "checkpoints").resolve())
    trainer["export_path"] = str((args.run_root / "exports").resolve())
    rlsd["enabled"] = args.condition == "rlsd"
    rlsd["evidence_dir"] = str((args.run_root / "evidence").resolve()) if args.condition == "rlsd" else ""

    if rlsd["lambda"] != 0.5 or rlsd["reweight_clip_range"] != 0.2 or rlsd["oracle_required"] is not True:
        raise AssertionError("formal RLSD parameters are not explicitly frozen")
    if trainer["updates"] != 20 or trainer["epochs"] != 1 or trainer["update_epochs_per_batch"] != 1:
        raise AssertionError("formal training budget changed")
    if trainer["sequence"]["max_prompt_length"] != 2048 or trainer["sequence"]["max_input_length"] != 2048:
        raise AssertionError("formal input length must remain 2048")
    if trainer["train_batch_size"] != 4 or config["generator"]["n_samples_per_prompt"] != 4:
        raise AssertionError("formal batch geometry changed")

    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(config, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    print(json.dumps({"status": "PASS", "condition": args.condition, "seed": args.seed, "output": str(args.output)}))


if __name__ == "__main__":
    main()
