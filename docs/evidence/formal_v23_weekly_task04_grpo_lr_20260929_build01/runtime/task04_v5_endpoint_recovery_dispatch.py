"""Allowlisted TASK04 wrapper around the pinned TASK03 N20 endpoint evaluator."""

from __future__ import annotations

import hashlib
import importlib.util
import sys
from pathlib import Path
from types import ModuleType


TASK03_ROOT = Path("/mnt/data/ywj/formal_v23_weekly_task03_grpo_length_20260928_build04")
TASK04_ROOT = Path("/mnt/data/ywj/formal_v23_weekly_task04_grpo_lr_20260929_build01")
N20_ROOT = Path("/mnt/data/ywj/formal_v23_monday_n36_pilot_20260926/recovery/post_incident_n20_20260927/training/seed17_n20_controlled_20260927")
TASK03_EVALUATOR = TASK03_ROOT / "runtime/task03_eval.py"
EXPECTED_TASK03_EVALUATOR_SHA256 = "f93b649863b0c9707d64cb61b7ddfdeade274ffd2c3ff5159d5dfb75d8db0476"
CONDITIONS = {
    "TASK04_GRPO_LR_LOW_U10": (
        TASK04_ROOT / "compat/lr_low_recovery169_v5_update10/policy",
        TASK04_ROOT / "runs/lr_low_recovery169_v5_endpoint",
    ),
    "TASK04_GRPO_LR_HIGH_U10": (
        TASK04_ROOT / "compat/lr_high_update10/policy",
        TASK04_ROOT / "runs/lr_high_endpoint",
    ),
}


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for block in iter(lambda: stream.read(4 * 1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest()


def configure_evaluator(module: ModuleType, task04_root: Path, task03_root: Path, n20_root: Path) -> ModuleType:
    task04_root = task04_root.resolve()
    task03_root = task03_root.resolve()
    n20_root = n20_root.resolve()
    module.TASK03_ROOT = task04_root
    module.ROOT = task04_root
    module.MANIFEST = task03_root / "manifests/task03_eval_manifest.json"
    module.TRAIN_PARQUET = n20_root / "data/train20_seed17.parquet"
    module.EVAL_TARGETS = {
        "TASK04_GRPO_LR_LOW_U10": (
            task04_root / "compat/lr_low_recovery169_v5_update10/policy",
            task04_root / "runs/lr_low_recovery169_v5_endpoint",
        ),
        "TASK04_GRPO_LR_HIGH_U10": (
            task04_root / "compat/lr_high_update10/policy",
            task04_root / "runs/lr_high_endpoint",
        ),
    }
    return module


def load_frozen_evaluator(
    evaluator_path: Path = TASK03_EVALUATOR,
    task04_root: Path = TASK04_ROOT,
    task03_root: Path = TASK03_ROOT,
    n20_root: Path = N20_ROOT,
) -> ModuleType:
    evaluator_path = evaluator_path.resolve(strict=True)
    if evaluator_path.is_symlink() or sha256_file(evaluator_path) != EXPECTED_TASK03_EVALUATOR_SHA256:
        raise RuntimeError("pinned TASK03 evaluator path/SHA256 mismatch")
    spec = importlib.util.spec_from_file_location("task04_pinned_task03_eval", evaluator_path)
    if spec is None or spec.loader is None:
        raise RuntimeError("cannot construct import spec for pinned TASK03 evaluator")
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module
    spec.loader.exec_module(module)
    return configure_evaluator(module, task04_root, task03_root, n20_root)


def main() -> None:
    module = load_frozen_evaluator()
    args = sys.argv[1:]
    if "--condition" not in args:
        raise RuntimeError("TASK04 evaluator requires an explicit allowlisted --condition")
    condition = args[args.index("--condition") + 1]
    if condition not in module.EVAL_TARGETS:
        raise RuntimeError(f"condition is outside TASK04 endpoint allowlist: {condition}")
    module.main()


if __name__ == "__main__":
    main()
