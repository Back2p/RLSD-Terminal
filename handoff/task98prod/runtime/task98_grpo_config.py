"""Task98-PROD GRPO config resolver and frozen-science validator.

Only a small path/label/checkpoint-output allowlist may differ from the byte-
frozen Task86 five-update GRPO configuration. This module is model-free.
"""
from __future__ import annotations

import copy
import hashlib
import json
from pathlib import Path
from typing import Any

HERE = Path(__file__).resolve().parent
CONFIG_ROOT = HERE.parent / "config"
BASE_CONFIG = CONFIG_ROOT / "task86_frozen_grpo_base.json"
BASE_CONFIG_SHA256 = "963de29589326e893326f4119e4dab1c27efcdffb3367d283550b2214fe0b26f"
SCIENCE_CONFIG = CONFIG_ROOT / "task98_prod_science.json"
TRAIN_DATA = Path("/mnt/data/ywj/task86_sft_grpo_20261018/data/grpo_train10_schedule_seed17_recovery03.parquet")

ALLOWED_DIFFS = {
    "data.train_data[0]",
    "trainer.policy.model.path",
    "trainer.ckpt_interval",
    "trainer.ckpt_path",
    "trainer.export_path",
    "trainer.project_name",
    "trainer.run_name",
    "trainer.terminal_rlsd.evidence_dir",
    "trainer.turn_credit.accounting_path",
    "trainer.turn_credit.provenance_path",
}


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with Path(path).open("rb") as stream:
        for chunk in iter(lambda: stream.read(4 * 1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def canonical_sha(value: Any) -> str:
    raw = json.dumps(value, sort_keys=True, separators=(",", ":"),
                     ensure_ascii=False).encode("utf-8")
    return hashlib.sha256(raw).hexdigest()


def _get(root: dict[str, Any], dotted: str) -> Any:
    value: Any = root
    for part in dotted.split("."):
        value = value[part]
    return value


def _set(root: dict[str, Any], dotted: str, value: Any) -> None:
    target = root
    parts = dotted.split(".")
    for part in parts[:-1]:
        target = target[part]
    target[parts[-1]] = value


def diff_paths(before: Any, after: Any, prefix: str = "") -> list[str]:
    if isinstance(before, dict) and isinstance(after, dict):
        result: list[str] = []
        for key in sorted(set(before) | set(after)):
            path = f"{prefix}.{key}" if prefix else key
            if key not in before or key not in after:
                result.append(path)
            else:
                result.extend(diff_paths(before[key], after[key], path))
        return result
    if isinstance(before, list) and isinstance(after, list):
        if len(before) != len(after):
            return [prefix]
        result = []
        for index, (left, right) in enumerate(zip(before, after)):
            result.extend(diff_paths(left, right, f"{prefix}[{index}]"))
        return result
    return [] if before == after else [prefix]


def resolve_config(*, model_root: Path, run_root: Path,
                   train_data: Path = TRAIN_DATA,
                   export_root: Path | None = None,
                   base_path: Path = BASE_CONFIG) -> tuple[dict[str, Any], dict[str, Any]]:
    if base_path.is_symlink() or not base_path.is_file():
        raise ValueError("Task98 frozen GRPO base config is missing or indirect")
    observed_base_sha = sha256_file(base_path)
    if observed_base_sha != BASE_CONFIG_SHA256:
        raise ValueError("Task98 frozen GRPO base config SHA256 mismatch")
    base = json.loads(base_path.read_text(encoding="utf-8"))
    model = Path(model_root)
    run = Path(run_root)
    export = Path(export_root) if export_root is not None else run / "exports"
    if not model.is_absolute() or not run.is_absolute() or not export.is_absolute():
        raise ValueError("Task98 GRPO model and run paths must be absolute")
    if any("task86" in str(path).casefold() for path in (model, run, export)):
        raise ValueError("Task98 GRPO paths may not reuse a Task86 model or run root")
    resolved = copy.deepcopy(base)
    values = {
        "data.train_data": [str(train_data)],
        "trainer.policy.model.path": str(model),
        "trainer.ckpt_interval": 0,
        "trainer.ckpt_path": str(run / "checkpoints"),
        "trainer.export_path": str(export),
        "trainer.project_name": "task98_expanded_sft_grpo",
        "trainer.run_name": "task98_m2prime_grpo_seed17_u5",
        "trainer.terminal_rlsd.evidence_dir": str(run / "metrics/terminal_rlsd_evidence"),
        "trainer.turn_credit.accounting_path": str(run / "metrics/accounting.jsonl"),
        "trainer.turn_credit.provenance_path": str(run / "metrics/provenance.jsonl"),
    }
    changes = []
    for path, new_value in values.items():
        old_value = _get(base, path)
        _set(resolved, path, new_value)
        if old_value != new_value:
            changes.append({"path": path, "before": old_value, "after": new_value})
    changed = set(diff_paths(base, resolved))
    if changed != ALLOWED_DIFFS:
        unexpected = sorted(changed - ALLOWED_DIFFS)
        missing = sorted(ALLOWED_DIFFS - changed)
        raise ValueError(f"Task98 GRPO config diff contract mismatch: unexpected={unexpected}, missing={missing}")
    validate_scientific_config(resolved)
    return resolved, {
        "base_config_path": str(base_path.resolve(strict=True)),
        "base_config_sha256": observed_base_sha,
        "resolved_config_canonical_sha256": canonical_sha(resolved),
        "resolved_config_file_sha256": hashlib.sha256(
            (json.dumps(resolved, sort_keys=True, indent=2, ensure_ascii=False) + "\n").encode()
        ).hexdigest(),
        "allowed_changed_paths": sorted(changed),
        "changes": changes,
        "scientific_fields_unchanged": True,
    }


def validate_scientific_config(config: dict[str, Any]) -> dict[str, Any]:
    trainer = config["trainer"]
    algorithm = trainer["algorithm"]
    policy = trainer["policy"]
    sampling = config["generator"]["sampling_params"]
    checks = {
        "top_level_turn_credit": config["turn_credit"]["condition"] == "grpo",
        "nested_turn_credit": trainer["turn_credit"]["condition"] == "grpo",
        "algorithm": algorithm["advantage_estimator"] == "grpo",
        "seed": int(trainer["seed"]) == 17 and int(config["turn_credit"]["seed"]) == 17,
        "updates": int(trainer["epochs"]) == 1 and int(trainer["train_batch_size"]) == 4
            and int(trainer["policy_mini_batch_size"]) == 4,
        "rollouts": int(config["generator"]["n_samples_per_prompt"]) == 4,
        "temperature_top_p": float(sampling["temperature"]) == 0.7 and float(sampling["top_p"]) == 0.95,
        "horizon": int(config["generator"]["max_turns"]) == 8,
        "learning_rate": float(policy["optimizer_config"]["lr"]) == 1e-6,
        "kl": algorithm["use_kl_loss"] is True and float(algorithm["kl_loss_coef"]) == 0.001
            and algorithm["use_kl_in_reward"] is False,
        "tp_sp": int(config["generator"]["inference_engine_tensor_parallel_size"]) == 4
            and int(policy["sequence_parallel_size"]) == 2,
        "no_critic": trainer["critic"]["model"]["path"] is None,
        # The frozen Task86 plain-GRPO base has no teacher subsystem or teacher
        # model binding. Reject any future/overlay field that turns one on;
        # absence is the frozen-off state, not an implicit default we may alter.
        "no_teacher": not _contains_enabled_teacher(config),
        "no_rlsd": trainer["terminal_rlsd"]["enabled"] is False,
        "fresh_no_resume": trainer["resume_mode"] == "none" and trainer.get("resume_path") is None,
        "no_intermediate_checkpoint": int(trainer["ckpt_interval"]) == 0
            and int(trainer["hf_save_interval"]) == -1,
        "final_export_only": trainer["turn_credit"]["save_final_export"] is True,
        "loss_reduction": algorithm["loss_reduction"] == "token_mean",
    }
    failed = [key for key, value in checks.items() if not value]
    if failed:
        raise ValueError(f"Task98 scientific GRPO config mismatch: {failed}")
    return {"status": "PASS", "checks": checks}


def _contains_enabled_teacher(value: Any, path: str = "") -> bool:
    """Conservatively reject enabled teacher switches anywhere in the config."""
    if isinstance(value, dict):
        for key, child in value.items():
            key_path = f"{path}.{key}" if path else str(key)
            if "teacher" in str(key).casefold() and child is True:
                return True
            if _contains_enabled_teacher(child, key_path):
                return True
    elif isinstance(value, (list, tuple)):
        return any(_contains_enabled_teacher(child, f"{path}[{index}]")
                   for index, child in enumerate(value))
    return False
