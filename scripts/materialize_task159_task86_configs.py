#!/usr/bin/env python3
"""Validate frozen Task86 inputs and materialize Task159 seed-17 configs.

Model weights are hashed, never loaded.  This script only writes the three
resolved JSON configs and a redacted identity summary; it does not create run
roots, Claims, checkpoints, or rollout directories.
"""

from __future__ import annotations

import argparse
import ast
import copy
import hashlib
import importlib
import json
import os
from pathlib import Path
import subprocess
import sys
from typing import Any


TASK86_TRAIN_PARQUET = Path(
    "/mnt/data/ywj/task86_sft_grpo_20261018/data/grpo_train10_schedule_seed17_recovery03.parquet"
)
TASK86_SCHEDULE = Path(
    "/mnt/data/ywj/task86_sft_grpo_20261018/manifests/TASK86_GRPO_SCHEDULE_RECOVERY03.json"
)
TASK86_BASE_CONFIG = Path(
    "/mnt/data/ywj/formal_v23_monday_n36_pilot_20260926/recovery/post_incident_n20_20260927/"
    "training/seed17_n20_controlled_20260927/configs/grpo.json"
)
TASK117_MODEL = Path(
    "/mnt/data/ywj/task117_posthoc_cpu_merge_20261021/models/M2_POSTHOC_CANDIDATE"
)
TASK117_MODEL_TREE_SHA256 = "56cf8bc142166988e12f51a191177fef2dd70dd61701916e68a28bc638fd075e"
TASK117_MODEL_FILE_COUNT = 14
TASK117_MODEL_BYTES = 16_397_433_728
TASK117_CONFIG_SHA256 = "434a5e1130330ca50d8f5bf89619f0931895b19039add18aa4f612bc6e596ca4"
TASK86_TRAIN_PARQUET_SHA256 = "5db4eeef935468be20da4499f44a16c2ae267d7805072c2269d55e4838bb7f5c"
TASK86_SCHEDULE_SHA256 = "85567df8cab82f83cb1d308ce09f58a39137cb135afd7e1b263763eec7545e94"
TASK86_BASE_CONFIG_SHA256 = "963de29589326e893326f4119e4dab1c27efcdffb3367d283550b2214fe0b26f"
EXPECTED_CONDITIONS = ("baseline", "hindsight", "hierarchical")


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for chunk in iter(lambda: stream.read(4 * 1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def _require(condition: bool, message: str) -> None:
    if not condition:
        raise RuntimeError(message)


def _load_task86_runner(runner_root: Path):
    runner_root = runner_root.resolve(strict=True)
    sys.path.insert(0, str(runner_root))
    return importlib.import_module("task86_grpo_runner")


def _system_message_sha256(project_root: Path) -> str:
    module_path = project_root / "src/terminal_rlsd/termigen_skyrl_env.py"
    tree = ast.parse(module_path.read_text(encoding="utf-8"), filename=str(module_path))
    values: list[str] = []
    for node in ast.walk(tree):
        if isinstance(node, ast.Assign) and any(
            isinstance(target, ast.Name) and target.id == "ENDLESS_SYSTEM_MESSAGE"
            for target in node.targets
        ):
            value = node.value
            if isinstance(value, ast.Call) and isinstance(value.func, ast.Attribute) and value.func.attr == "strip":
                value = value.func.value
            try:
                values.append(ast.literal_eval(value))
            except (ValueError, TypeError):
                continue
    _require(len(values) == 1 and isinstance(values[0], str), "cannot resolve the frozen Task86 system prompt")
    return hashlib.sha256(values[0].strip().encode("utf-8")).hexdigest()


def _first_imported_source(relative: str, roots: list[Path]) -> Path:
    matches = [root / relative for root in roots if (root / relative).is_file()]
    _require(bool(matches), f"pinned SkyRL source is missing: {relative}")
    return matches[0].resolve(strict=True)


def _clean_checkout(project_root: Path, expected_commit: str) -> None:
    actual = subprocess.check_output(
        ["git", "-C", str(project_root), "rev-parse", "HEAD"], text=True
    ).strip()
    _require(actual == expected_commit, f"execution checkout SHA mismatch: {actual}")
    dirty = subprocess.check_output(
        ["git", "-C", str(project_root), "status", "--porcelain"], text=True
    ).strip()
    _require(not dirty, "configuration materialization requires a clean execution checkout")


def _validate_task86_rows(runner, project_root: Path) -> tuple[dict[str, Any], dict[str, str]]:
    import pyarrow.parquet as pq

    _require(sha256_file(TASK86_TRAIN_PARQUET) == TASK86_TRAIN_PARQUET_SHA256, "Task86 parquet SHA mismatch")
    _require(sha256_file(TASK86_SCHEDULE) == TASK86_SCHEDULE_SHA256, "Task86 schedule SHA mismatch")
    manifest = json.loads(TASK86_SCHEDULE.read_text(encoding="utf-8"))
    rows, observed_data_sha = runner._read_frozen_train_rows(TASK86_TRAIN_PARQUET)
    ordered_ids = [entry["task_id"] for entry in manifest["entries"]]
    binding = runner._validate_frozen_train_rows(rows, ordered_ids)
    _require(observed_data_sha == TASK86_TRAIN_PARQUET_SHA256, "Task86 runner read a different parquet")
    _require(binding["row_count"] == 20 and binding["task_id_count"] == 10, "Task86 schedule cardinality mismatch")

    source_path = Path(manifest["source_task83_parquet"]).resolve(strict=True)
    _require(sha256_file(source_path) == manifest["source_task83_parquet_sha256"], "Task83 TRAIN source SHA mismatch")
    source_rows = pq.read_table(source_path, columns=["extra_info"]).to_pylist()
    source_guides: dict[str, set[str]] = {}
    for row in source_rows:
        info = row.get("extra_info") or {}
        task_id = info.get("task_id")
        guide = info.get("oracle_guideline")
        if isinstance(task_id, str) and isinstance(guide, str) and guide.strip():
            source_guides.setdefault(task_id, set()).add(guide)

    expected_system_sha = _system_message_sha256(project_root)
    task_guides: dict[str, set[str]] = {}
    input_prompt_hashes: list[str] = []
    source_matches = 0
    for row in rows:
        info = row["extra_info"]
        task_id = info["task_id"]
        guide = info.get("oracle_guideline")
        _require(isinstance(guide, str) and guide.strip(), "a Task86 TRAIN row lacks its frozen oracle guideline")
        task_guides.setdefault(task_id, set()).add(guide)
        _require(guide not in "\n".join(str(message.get("content", "")) for message in row["prompt"]),
                 "privileged guideline text is present in a student prompt")
        messages = row["prompt"]
        _require(
            len(messages) == 2
            and messages[0].get("role") == "system"
            and messages[1].get("role") == "user"
            and hashlib.sha256(str(messages[0].get("content", "")).strip().encode("utf-8")).hexdigest()
            == expected_system_sha
            and messages[1].get("content") == info.get("task_instruction"),
            "Task86 student prompt differs from the frozen H8 prompt contract",
        )
        input_prompt_hashes.append(hashlib.sha256(json.dumps(messages, ensure_ascii=False, sort_keys=True).encode()).hexdigest())
        candidates = source_guides.get(task_id, set())
        _require(len(candidates) == 1 and guide in candidates, "Task86 guideline is not uniquely tied to the source TRAIN task")
        source_matches += 1

    _require(len(task_guides) == 10 and all(len(values) == 1 for values in task_guides.values()),
             "Task86 guideline identity is not stable per task")
    guideline_hashes = {
        task_id: hashlib.sha256(next(iter(values)).encode("utf-8")).hexdigest()
        for task_id, values in sorted(task_guides.items())
    }
    by_update: dict[str, list[str]] = {}
    for entry in manifest["entries"]:
        by_update.setdefault(str(entry["update"]), []).append(entry["task_id"])
    _require(set(by_update) == {"1", "2", "3", "4", "5"}, "Task86 update identities are incomplete")
    _require(all(len(value) == 4 and len(set(value)) == 4 for value in by_update.values()),
             "Task86 update must contain four distinct tasks")
    row_updates = [row["extra_info"].get("schedule_update") for row in rows]
    _require(row_updates == [entry["update"] for entry in manifest["entries"]], "Task86 update order mismatch")
    return (
        {
            "row_count": len(rows),
            "unique_train_task_count": len(task_guides),
            "updates": len(by_update),
            "tasks_per_update": 4,
            "rollouts_per_task": 4,
            "rollouts_per_arm": 80,
            "schedule_manifest_sha256": TASK86_SCHEDULE_SHA256,
            "parquet_sha256": TASK86_TRAIN_PARQUET_SHA256,
            "task83_train_source_sha256": manifest["source_task83_parquet_sha256"],
            "guideline_source_matches": source_matches,
            "unique_guideline_task_hashes": guideline_hashes,
            "student_prompt_hashes": input_prompt_hashes,
            "task_ids_by_update": by_update,
            "schedule_binding": binding,
            "heldout_overlap_count": len(set(task_guides) & set(manifest["task86_heldout_task_ids"])),
            "privileged_guideline_in_student_prompt": False,
        },
        guideline_hashes,
    )


def _build_external_bindings(project_root: Path, runner) -> tuple[list[str], dict[str, dict[str, str]], dict[str, Any]]:
    pf = runner.pf
    from terminal_rlsd.task86_wiring import task117_model_tree_identity

    adapter = pf.N20_TERMIGEN_ADAPTER.resolve(strict=True)
    # Use the exact files named by the frozen Task86 runner; do not reconstruct
    # their locations from a nearby runtime directory.
    template_fix = Path(runner.TEMPLATE_FIX_PATH).resolve(strict=True)
    ray_hook = Path(runner.RAY_CHILD_TEMPLATE_HOOK_PATH).resolve(strict=True)
    frozen_runner = Path(runner.__file__).resolve(strict=True)
    preflight = Path(pf.__file__).resolve(strict=True)

    roots = [project_root / "src", *[Path(root) for root in pf.PYTHONPATH_ENV_ROOTS]]
    roots = [root.resolve(strict=True) for root in roots]
    _require(len(roots) == len(set(roots)), "Task159 PYTHONPATH roots are not unique")
    _require(roots[0] == (project_root / "src").resolve(strict=True), "Task159 src must lead PYTHONPATH")

    # Task159's runtime environment files must remain byte-identical to the
    # Task86 overlay that was actually qualified; only the RLSD trainer code
    # is new in this branch.
    overlay_pkg = pf.TERMINAL_RLSD_OVERLAY / "terminal_rlsd"
    for relative in ("termigen_env.py", "termigen_skyrl_env.py"):
        local_file = project_root / "src/terminal_rlsd" / relative
        frozen_file = overlay_pkg / relative
        _require(sha256_file(local_file) == sha256_file(frozen_file), f"Task86 environment source differs: {relative}")

    model_path = TASK117_MODEL.resolve(strict=True)
    model_identity = task117_model_tree_identity(model_path)
    _require(
        model_identity == (TASK117_MODEL_FILE_COUNT, TASK117_MODEL_BYTES, TASK117_MODEL_TREE_SHA256),
        "Task117 candidate model tree identity mismatch",
    )
    config_path = model_path / "config.json"
    _require(sha256_file(config_path) == TASK117_CONFIG_SHA256, "Task117 config.json SHA mismatch")
    model_config = json.loads(config_path.read_text(encoding="utf-8"))
    _require(model_config.get("model_type") == "qwen3", "Task117 candidate config is not Qwen3")

    bound_files: dict[str, dict[str, str]] = {}
    for key, path in {
        "task159_runner": project_root / "scripts/turn_credit_pilot_train.py",
        "task159_wiring": project_root / "src/terminal_rlsd/task86_wiring.py",
        "task159_advantages": project_root / "src/terminal_rlsd/advantages.py",
        "task86_n20_adapter": adapter,
        "task86_template_override": template_fix,
        "task86_ray_child_hook": ray_hook,
        "task86_runner": frozen_runner,
        "task86_preflight": preflight,
    }.items():
        bound_files[key] = {"path": str(path.resolve(strict=True)), "sha256": sha256_file(path.resolve(strict=True))}

    # Pin every SkyRL module that Task86's last successful import contract
    # selected, using the first matching source in that exact search order.
    for relative, expected_sha in pf.SKYRL_IMPORTED_SOURCE_FILE_HASHES.items():
        selected = _first_imported_source(relative, roots[1:])
        _require(sha256_file(selected) == expected_sha, f"pinned SkyRL source changed: {relative}")
        bound_files[f"skyrl:{relative}"] = {"path": str(selected), "sha256": expected_sha}

    utils_path = _first_imported_source("skyrl_train/generators/utils.py", roots[1:])
    generator_path = _first_imported_source("skyrl_train/generators/skyrl_gym_generator.py", roots[1:])
    template_baseline = (pf.SFT_STATUS_ROOT / "sft_candidate1_qwen3_8b_merged_seed17").resolve(strict=True)
    return (
        [str(root) for root in roots],
        bound_files,
        {
            "model_path": str(model_path),
            "model_identity": {
                "file_count": model_identity[0],
                "bytes": model_identity[1],
                "tree_sha256": model_identity[2],
                "config_sha256": TASK117_CONFIG_SHA256,
                "model_type": model_config["model_type"],
                "provenance_label": "M2_POSTHOC_CANDIDATE; Task115/117 post-hoc artifact, not a standard completed SFT run",
            },
            "template_baseline_model_path": str(template_baseline),
            "template_override_path": str(template_fix),
            "template_override_sha256": sha256_file(template_fix),
            "ray_child_template_hook_path": str(ray_hook),
            "ray_child_template_hook_sha256": sha256_file(ray_hook),
            "skyrl_template_sources": {
                "utils_path": str(utils_path),
                "utils_sha256": sha256_file(utils_path),
                "generator_path": str(generator_path),
                "generator_sha256": sha256_file(generator_path),
            },
            "task86_adapter_sha256": sha256_file(adapter),
            "task86_adapter_path": str(adapter),
            "task86_env_id": pf.TERMIGEN_ENV_ID,
            "task86_env_entry_point": "n20_termigen_adapter:N20TermiGenSkyRLEnv",
            "task86_original_sif_and_source_bindings": "preserved in frozen parquet and schedule manifest; no SIF or environment was executed here",
        },
    )


def _set_nested(config: dict[str, Any], dotted: str, value: Any) -> None:
    parts = dotted.split(".")
    node = config
    for part in parts[:-1]:
        node = node.setdefault(part, {})
        _require(isinstance(node, dict), f"configuration path is not a mapping: {dotted}")
    node[parts[-1]] = value


def _get_nested(config: dict[str, Any], dotted: str) -> Any:
    node: Any = config
    for part in dotted.split("."):
        node = node[part]
    return node


def _flatten(value: Any, prefix: str = "") -> dict[str, Any]:
    if isinstance(value, dict):
        result: dict[str, Any] = {}
        for key, item in value.items():
            path = f"{prefix}.{key}" if prefix else key
            result.update(_flatten(item, path))
        return result
    if isinstance(value, list):
        result = {}
        for index, item in enumerate(value):
            result.update(_flatten(item, f"{prefix}[{index}]"))
        return result
    return {prefix: value}


def _materialize_configs(
    base: dict[str, Any],
    *,
    project_root: Path,
    execution_commit: str,
    output_dir: Path,
    pythonpath_roots: list[str],
    source_bindings: dict[str, dict[str, str]],
    model_identity: dict[str, Any],
    external_identity: dict[str, Any],
    data_identity: dict[str, Any],
    system_prompt_sha256: str,
) -> tuple[dict[str, dict[str, Any]], dict[str, Any]]:
    task_root = output_dir.parent
    run_parent = task_root / "runs" / "seed17"
    run_roots = {condition: run_parent / condition for condition in EXPECTED_CONDITIONS}
    for run_root in run_roots.values():
        _require(not run_root.exists() and not run_root.is_symlink(), f"refusing to reuse an existing Task159 run root: {run_root}")

    ordered_ids_by_update = data_identity["task_ids_by_update"]
    configs: dict[str, dict[str, Any]] = {}
    for condition in EXPECTED_CONDITIONS:
        config = copy.deepcopy(base)
        run_root = run_roots[condition]
        _set_nested(config, "data.train_data", [str(TASK86_TRAIN_PARQUET)])
        _set_nested(config, "data.val_data", [])
        _set_nested(config, "environment.env_class", "termigen_formal_v23_h8_screen")
        _set_nested(config, "environment.skyrl_gym.termigen_formal_v23_h8_screen", {})
        _set_nested(config, "generator.n_samples_per_prompt", 4)
        _set_nested(config, "generator.max_turns", 8)
        _set_nested(config, "generator.max_input_length", 36608)
        _set_nested(config, "generator.sampling_params.max_generate_length", 4096)
        _set_nested(config, "trainer.policy.model.path", str(TASK117_MODEL.resolve(strict=True)))
        _set_nested(config, "trainer.seed", 17)
        _set_nested(config, "trainer.epochs", 1)
        _set_nested(config, "trainer.train_batch_size", 4)
        _set_nested(config, "trainer.update_epochs_per_batch", 1)
        _set_nested(config, "trainer.eval_before_train", False)
        _set_nested(config, "trainer.eval_interval", -1)
        _set_nested(config, "trainer.project_name", "task159_task86_seed17")
        _set_nested(config, "trainer.run_name", f"task159_task86_{condition}_seed17")
        _set_nested(config, "trainer.ckpt_path", str(run_root / "checkpoints"))
        _set_nested(config, "trainer.export_path", str(run_root / "exports"))
        _set_nested(config, "trainer.resume_mode", "none")
        _set_nested(config, "trainer.resume_path", None)
        _set_nested(config, "trainer.algorithm.advantage_estimator", "grpo")
        _set_nested(config, "trainer.turn_credit.condition", condition)
        _set_nested(config, "trainer.turn_credit.accounting_path", str(run_root / "metrics/accounting.jsonl"))
        _set_nested(config, "trainer.turn_credit.provenance_path", str(run_root / "metrics/provenance.jsonl"))
        _set_nested(config, "trainer.turn_credit.save_final_export", True)
        _set_nested(config, "trainer.terminal_rlsd.enabled", condition == "hierarchical")
        _set_nested(config, "trainer.terminal_rlsd.lambda", 0.5)
        _set_nested(config, "trainer.terminal_rlsd.reweight_clip_range", 0.2)
        _set_nested(config, "trainer.terminal_rlsd.oracle_required", True)
        _set_nested(config, "trainer.terminal_rlsd.evidence_dir", str(run_root / "metrics/terminal_rlsd_evidence"))

        config["turn_credit"] = {
            "condition": condition,
            "seed": 17,
            "max_critic_invalid_ratio": 0.05,
            "critic_max_trajectory_requests": 80,
            "critic_max_output_tokens": 128,
            "critic_beta": 0.5,
            "critic_criticality_clip": 1.0,
            "critic_model_source": "same frozen Task117 M2_POSTHOC_CANDIDATE, inference only; no separate teacher checkpoint",
            "critic": {
                "num_engines": 1,
                "tensor_parallel_size": 2,
                "gpu_memory_utilization": 0.45,
                "max_num_batched_tokens": 1024,
                "max_num_seqs": 4,
                "max_input_length": 36608,
                "enforce_eager": True,
                "enable_prefix_caching": False,
                "temperature": 0.0,
                "max_tokens_per_trajectory": 128,
            },
        }
        config["task86"] = {
            "schema": "task159_task86_train10_resolved_config_v1",
            "project_root": str(project_root),
            "execution_commit": execution_commit,
            "pythonpath_roots": pythonpath_roots,
            "source_file_sha256": source_bindings,
            "environment_id": external_identity["task86_env_id"],
            "environment_entry_point": external_identity["task86_env_entry_point"],
            "training_parquet": str(TASK86_TRAIN_PARQUET),
            "training_parquet_sha256": TASK86_TRAIN_PARQUET_SHA256,
            "schedule_manifest": str(TASK86_SCHEDULE),
            "schedule_manifest_sha256": TASK86_SCHEDULE_SHA256,
            "ordered_task_ids_by_update": ordered_ids_by_update,
            "runtime_root": str(run_root / "runtime"),
            "rollouts_per_prompt": 4,
            "expected_updates": 5,
            "expected_rollouts_per_arm": 80,
            "system_message_sha256": system_prompt_sha256,
            "model_path": model_identity["model_path"],
            "model_identity": model_identity["model_identity"],
            "template_baseline_model_path": external_identity["template_baseline_model_path"],
            "template_override_path": external_identity["template_override_path"],
            "template_override_sha256": external_identity["template_override_sha256"],
            "skyrl_template_sources": external_identity["skyrl_template_sources"],
            "oracle_guideline_source": {
                "source_parquet_sha256": data_identity["task83_train_source_sha256"],
                "row_matches": data_identity["guideline_source_matches"],
                "unique_task_guideline_sha256": data_identity["unique_guideline_task_hashes"],
                "student_prompt_contains_guideline": False,
                "channel": "Task86 patched Trainer teacher-only input; not passed into the environment adapter or student prompt",
            },
            "method_activation_contract": {
                "hindsight_enabled_for": ["hindsight", "hierarchical"],
                "hierarchical_teacher": "same actor model, torch.no_grad forward, student response token IDs reused exactly",
                "token_credit_sign_source": "A_turn",
                "critic_fallback_limit": 0.05,
                "zero_teacher_delta_or_zero_effective_token_change_is_not_accepted_as_method_activation": True,
            },
        }
        configs[condition] = config

    flat = {condition: _flatten(config) for condition, config in configs.items()}
    keys = set(flat[EXPECTED_CONDITIONS[0]])
    _require(all(set(flat[condition]) == keys for condition in EXPECTED_CONDITIONS), "A/B/C resolved config shapes differ")
    allowed_differences = {
        "turn_credit.condition",
        "trainer.terminal_rlsd.enabled",
        "trainer.run_name",
        "trainer.ckpt_path",
        "trainer.export_path",
        "trainer.turn_credit.condition",
        "trainer.turn_credit.accounting_path",
        "trainer.turn_credit.provenance_path",
        "trainer.terminal_rlsd.evidence_dir",
        "task86.runtime_root",
        "task86.method_activation_contract.hindsight_enabled_for",  # same value in all arms; retained for schema clarity
    }
    differences = {
        key: {condition: flat[condition][key] for condition in EXPECTED_CONDITIONS}
        for key in sorted(keys)
        if len({json.dumps(flat[condition][key], sort_keys=True) for condition in EXPECTED_CONDITIONS}) > 1
    }
    unexpected = set(differences) - allowed_differences
    _require(not unexpected, f"unregistered A/B/C configuration differences: {sorted(unexpected)}")

    # Separately prove that A preserves Task86's frozen training/generation
    # settings.  Only data/model identity, method plumbing, and output identity
    # may differ from the frozen Task86 GRPO config.
    base_flat = _flatten(base)
    baseline_flat = flat["baseline"]
    base_changes = {
        key: {"task86_base": base_flat.get(key), "task159_baseline": baseline_flat.get(key)}
        for key in sorted(set(base_flat) | set(baseline_flat))
        if base_flat.get(key) != baseline_flat.get(key)
    }
    allowed_base_paths = {
        "data.train_data[0]",
        "environment.env_class",
        "trainer.policy.model.path",
        "trainer.project_name",
        "trainer.run_name",
        "trainer.ckpt_path",
        "trainer.export_path",
        "trainer.terminal_rlsd.evidence_dir",
        "trainer.turn_credit.accounting_path",
        "trainer.turn_credit.provenance_path",
        "trainer.turn_credit.condition",
    }
    unexpected_base = [
        key for key in base_changes
        if key not in allowed_base_paths and not key.startswith(("turn_credit.", "task86."))
    ]
    _require(
        not unexpected_base,
        f"Task159 baseline changed unapproved Task86 config fields: {unexpected_base}",
    )
    for path, expected_value in {
        "trainer.seed": 17,
        "trainer.epochs": 1,
        "trainer.train_batch_size": 4,
        "trainer.update_epochs_per_batch": 1,
        "generator.max_turns": 8,
        "generator.n_samples_per_prompt": 4,
        "generator.max_input_length": 36608,
        "generator.sampling_params.max_generate_length": 4096,
        "generator.num_inference_engines": 1,
        "generator.inference_engine_tensor_parallel_size": 4,
        "generator.gpu_memory_utilization": 0.4,
        "generator.max_num_batched_tokens": 4096,
        "generator.max_num_seqs": 4,
    }.items():
        _require(
            _get_nested(configs["baseline"], path) == expected_value
            and _get_nested(base, path) == expected_value,
            f"Task159 must preserve the frozen Task86 value for {path}",
        )

    return configs, {
        "ab_allowed_differences": differences,
        "unexpected_ab_difference_paths": sorted(unexpected),
        "task86_base_allowed_changes": base_changes,
        "unexpected_task86_base_difference_paths": unexpected_base,
    }


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--project-root", type=Path, required=True)
    parser.add_argument("--execution-commit", required=True)
    parser.add_argument("--output-dir", type=Path, required=True)
    parser.add_argument("--task86-runner-root", type=Path, required=True)
    args = parser.parse_args()

    project_root = args.project_root.resolve(strict=True)
    output_dir = args.output_dir.resolve() if args.output_dir.exists() else args.output_dir.absolute()
    _require(len(args.execution_commit) == 40, "execution commit must be a full Git SHA")
    _clean_checkout(project_root, args.execution_commit)
    sys.path.insert(0, str(project_root / "src"))
    _require(not output_dir.exists() and not output_dir.is_symlink(), "refusing to overwrite config output directory")
    _require(sha256_file(TASK86_BASE_CONFIG) == TASK86_BASE_CONFIG_SHA256, "Task86 base config SHA mismatch")

    runner = _load_task86_runner(args.task86_runner_root)
    data_identity, guideline_hashes = _validate_task86_rows(runner, project_root)
    pythonpath_roots, source_bindings, external_identity = _build_external_bindings(project_root, runner)
    model_identity = {
        "model_path": external_identity["model_path"],
        "model_identity": external_identity["model_identity"],
    }
    _require(
        model_identity["model_identity"]["tree_sha256"] == TASK117_MODEL_TREE_SHA256,
        "Task117 live model SHA changed",
    )
    base = json.loads(TASK86_BASE_CONFIG.read_text(encoding="utf-8"))
    system_sha = _system_message_sha256(project_root)
    configs, differences = _materialize_configs(
        base,
        project_root=project_root,
        execution_commit=args.execution_commit,
        output_dir=output_dir,
        pythonpath_roots=pythonpath_roots,
        source_bindings=source_bindings,
        model_identity=model_identity,
        external_identity=external_identity,
        data_identity=data_identity,
        system_prompt_sha256=system_sha,
    )

    # Preserve the frozen Task86 optimizer/generation settings while asserting
    # the required shared seed-17, H8, rollout and update budget.
    for condition, config in configs.items():
        _require(config["trainer"]["seed"] == 17, f"{condition}: seed mismatch")
        _require(config["generator"]["max_turns"] == 8, f"{condition}: H8 mismatch")
        _require(config["generator"]["n_samples_per_prompt"] == 4, f"{condition}: rollout count mismatch")
        _require(config["trainer"]["train_batch_size"] == 4, f"{condition}: update batch mismatch")
        _require(config["trainer"]["epochs"] == 1, f"{condition}: epoch count mismatch")
        _require(len(config["data"]["train_data"]) == 1 and config["data"]["val_data"] == [],
                 f"{condition}: training data must be Task86-only with no validation rows")

    output_dir.mkdir(parents=True, exist_ok=False)
    config_hashes: dict[str, str] = {}
    config_paths: dict[str, str] = {}
    for condition, config in configs.items():
        path = output_dir / f"TASK159_{condition.upper()}_SEED17_RESOLVED.json"
        path.write_text(json.dumps(config, indent=2, sort_keys=True) + "\n", encoding="utf-8")
        config_hashes[condition] = sha256_file(path)
        config_paths[condition] = str(path)
    identity = {
        "schema": "TASK159_P1_RESOLVED_CONFIG_IDENTITY_V1",
        "status": "CONFIGS_MATERIALIZED_CPU_ONLY_NO_MODEL_LOAD",
        "execution_commit": args.execution_commit,
        "task86_data": {key: value for key, value in data_identity.items() if key not in ("student_prompt_hashes",)},
        "task117_model": model_identity["model_identity"],
        "task86_runtime": external_identity,
        "pythonpath_roots": pythonpath_roots,
        "source_bindings": source_bindings,
        "system_message_sha256": system_sha,
        "oracle_guideline_hashes": guideline_hashes,
        "config_paths": config_paths,
        "config_sha256": config_hashes,
        "config_difference_audit": differences,
        "training_plan": {
            "seed": 17,
            "updates_per_arm": 5,
            "tasks_per_update": 4,
            "rollouts_per_task": 4,
            "rollouts_per_arm": 80,
            "student_generation_request_upper_bound_per_arm": 640,
            "critic_trajectory_scores_upper_bound_per_hindsight_arm": 80,
            "critic_token_output_upper_bound_per_hindsight_arm": 10240,
            "model_loads": 0,
            "optimizer_updates": 0,
            "claims_created": 0,
        },
    }
    identity_path = output_dir / "TASK159_P1_CONFIG_IDENTITY.json"
    identity_path.write_text(json.dumps(identity, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    print(json.dumps({
        "status": identity["status"],
        "config_sha256": config_hashes,
        "identity_sha256": sha256_file(identity_path),
        "rollouts_per_arm": 80,
        "updates_per_arm": 5,
        "guideline_rows_source_matched": data_identity["guideline_source_matches"],
        "guideline_contents_emitted": False,
        "model_loaded": False,
        "optimizer_updates": 0,
    }, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
