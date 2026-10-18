#!/usr/bin/env python3
"""Versioned Task88 B-v3 runner adapter.

This adapter reuses the immutable, previously exercised Task88 B-v2 runtime
for Task83/Ray/model setup, while replacing only B-v3-owned schedule/config
bindings, plan/auth labels, and output roots.  It never mutates the B-v2 files.
"""

from __future__ import annotations

import argparse
import copy
import hashlib
import importlib.util
import json
import os
import re
import shutil
import subprocess
import sys
import time
from pathlib import Path
from typing import Any


ROOT = Path("/mnt/data/ywj/task88_grpo_20261018")
TASK86 = Path("/mnt/data/ywj/task86_sft_grpo_20261018")
TASK86_RECOVERY = TASK86 / "recovery04_raychildfix"
B2_RUNTIME = ROOT / "runtime_revision_4"
B2_RUNNER_PATH = B2_RUNTIME / "task88_runner_bv2.py"
B2_RUNNER_SHA256 = "32abb0a92e2a00cca187be17948f1d048b71bd056cd772eb0cb0929282b63986"
B2_CONFIG_PATH = ROOT / "config_revision_3/ARM_B_V2_RESOLVED_CONFIG.json"
B2_CONFIG_SHA256 = "5de629a7e4a8f06ec2f3ae8ff46620ca3ae3415c3ee8e2d9af39f47daaeb8627"
B3_SCHEDULE = ROOT / "data/schedules/arm_b_v3_20261018_r2/arm_b_v3_schedule.json"
B3_PARQUET = ROOT / "data/schedules/arm_b_v3_20261018_r2/arm_b_v3_train.parquet"
B3_SCHEDULE_SHA256 = "65641741d026ae57a44c90a35f64c9c309717b348a3f3f5c7a1e8d1057e3a47f"
B3_PARQUET_SHA256 = "661657c4b98a48261069aec09ce50e07ded8782a9565f58582ab2c5c3c35c18d"
B3_BUILDER_PATH = ROOT / "runtime_bv3_cpu_20261018_r2/build_task88_b_v3_schedule.py"
B3_BUILDER_SHA256 = "5acce7a1a09613f65f002bb2793567fb2c39b72716c6598b6241fcc44fb59a05"
B3_CONFIG_DIR = ROOT / "config_revision_b_v3"
B3_CONFIG = B3_CONFIG_DIR / "ARM_B_V3_RESOLVED_CONFIG.json"
B3_CONFIG_MANIFEST = B3_CONFIG_DIR / "ARM_B_V3_CONFIG_MANIFEST.json"
B3_STATUS = ROOT / "status/arm_b_v3"
B3_PLAN = B3_STATUS / "ARM_B_V3_EXECUTION_PLAN.json"
B3_PREFLIGHT = B3_STATUS / "ARM_B_V3_PREFLIGHT.json"
B3_AUTH = B3_STATUS / "ARM_B_V3_ONE_SHOT_AUTHORIZATION.json"
B3_RUN = ROOT / "runs/task88_m0_direct_grpo_u20_v3"
B3_CLAIM = B3_RUN / "TASK88_GRPO_CLAIM.json"
B3_AUTH_ISSUE = (
    "Back2p/RLSD-Terminal#3; conditional B-v3 authorization in issue comment 6248458519; "
    "Task88 scope and deadline in issue body"
)
B3_PLAN_SCHEMA = "task88-grpo-bounded-arm-b-v3-plan-v1"
B3_AUTH_STATUS = "TASK88_ONE_SHOT_ARM_B_V3_AUTHORIZED"
B3_CLAIM_STATUS = "TASK88_ARM_B_V3_GRPO_CLAIM_CONSUMED"
EXPECTED_TASK86_SPLIT_SHA = "b529ca5322cff1e7c7dfebf78075ab2a04cb4cc6e5efb953e5a7ec736d8a9b7e"
EXPECTED_TASK86_SCHEDULE_SHA = "85567df8cab82f83cb1d308ce09f58a39137cb135afd7e1b263763eec7545e94"
EXPECTED_TASK86_PARQUET_SHA = "5db4eeef935468be20da4499f44a16c2ae267d7805072c2269d55e4838bb7f5c"
EXPECTED_B2_SCHEDULE_SHA = "953cecbf8ff563a50ec202815934c66d1f0b857a6a0d03154007bc6f83336780"
EXPECTED_B2_PARQUET_SHA = "f5d0885c420fc5023d6e57d17ffb6a0abd4c36a723d054799b1375452bae2b46"
EXPECTED_B2_PLAN_CANONICAL_SHA = "d54a9fd124510d093b897514057dc249d6d3d09d990b83eb4e6f5f41bfddfd22"
EXPECTED_M0_TREE_SHA = "54d03d8193142a59c7ca05cc15cf504d64bd64d52583ebb340871bb4675e43db"
DISK_RESERVE_BYTES = 150_000_000_000
POST_RUN_FREE_BYTES = 100_000_000_000
EXPORT_BYTES = 32_778_904_174
RUNTIME_CACHE_RESERVE_BYTES = 16 * 1024**3
RAM_MIN_BYTES = 128 * 1024**3
UPDATES = 20
PROMPTS_PER_UPDATE = 4
ROLLOUTS_PER_PROMPT = 4
ROLLOUT_SLOTS = 320
STALE_IDENTITY_FIELDS = ("runtime_root", "sample_index", "rollout_slot", "effective_seed", "journal_path")


class B3Error(RuntimeError):
    pass


def sha_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for block in iter(lambda: stream.read(4 * 1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest()


def canonical_bytes(value: Any) -> bytes:
    return json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=False).encode("utf-8")


def canonical_sha(value: Any) -> str:
    return hashlib.sha256(canonical_bytes(value)).hexdigest()


def write_exclusive(path: Path, value: dict[str, Any], mode: int = 0o600) -> str:
    raw = (json.dumps(value, sort_keys=True, indent=2, ensure_ascii=False) + "\n").encode("utf-8")
    path.parent.mkdir(parents=True, exist_ok=True)
    fd = os.open(path, os.O_CREAT | os.O_EXCL | os.O_WRONLY, mode)
    try:
        with os.fdopen(fd, "wb", closefd=False) as stream:
            stream.write(raw)
            stream.flush()
            os.fsync(fd)
    finally:
        os.close(fd)
    dir_fd = os.open(path.parent, os.O_RDONLY)
    try:
        os.fsync(dir_fd)
    finally:
        os.close(dir_fd)
    return hashlib.sha256(raw).hexdigest()


def _deep_diffs(a: Any, b: Any, prefix: str = "") -> set[str]:
    if isinstance(a, dict) and isinstance(b, dict):
        changed: set[str] = set()
        for key in sorted(set(a) | set(b)):
            dotted = f"{prefix}.{key}" if prefix else key
            if key not in a or key not in b:
                changed.add(dotted)
            else:
                changed |= _deep_diffs(a[key], b[key], dotted)
        return changed
    return set() if a == b else {prefix}


def _replace_strings(value: Any, old: str, new: str) -> Any:
    if isinstance(value, dict):
        return {key: _replace_strings(item, old, new) for key, item in value.items()}
    if isinstance(value, list):
        return [_replace_strings(item, old, new) for item in value]
    if isinstance(value, str):
        return value.replace(old, new)
    return value


def _write_json_exclusive(path: Path, payload: dict[str, Any]) -> str:
    return write_exclusive(path, payload)


def ensure_b3_config(base: Any) -> tuple[str, str, str]:
    """Create a new B3 config from B2 by changing operational pointers only."""
    # _configure_base has already rebound base.CONFIGS["B"] to the new B3
    # target.  Read the immutable B2 input by its explicit path instead of
    # accidentally treating the absent B3 destination as its own source.
    old_cfg_path = B2_CONFIG_PATH
    if not old_cfg_path.is_file() or old_cfg_path.is_symlink() or sha_file(old_cfg_path) != B2_CONFIG_SHA256:
        raise B3Error("immutable B2 resolved config is missing, indirect, or changed")
    old_cfg = json.loads(old_cfg_path.read_text(encoding="utf-8"))
    old_run = str(ROOT / "runs/task88_m0_direct_grpo_u20_v2")
    new_run = str(B3_RUN)
    expected_cfg = _replace_strings(old_cfg, old_run, new_run)
    expected_cfg["data"]["train_data"] = [str(B3_PARQUET)]
    expected_cfg["trainer"]["project_name"] = "task88_controlled_grpo_bv3"
    expected_cfg["trainer"]["run_name"] = "task88_m0_direct_grpo_u20_v3_seed17"
    expected_changed = _deep_diffs(json.loads(base.BASE_CONFIG.read_text(encoding="utf-8")), expected_cfg)
    if expected_changed != set(base.EXPECTED_CHANGED_CONFIG_PATHS):
        raise B3Error(f"deterministic B3 config transformation changed unexpected paths: {sorted(expected_changed)}")
    if B3_CONFIG.exists() or B3_CONFIG_MANIFEST.exists():
        if not B3_CONFIG.is_file() or not B3_CONFIG_MANIFEST.is_file():
            raise B3Error("partial B3 config bundle exists; preserve and stop")
        cfg = json.loads(B3_CONFIG.read_text(encoding="utf-8"))
        manifest = json.loads(B3_CONFIG_MANIFEST.read_text(encoding="utf-8"))
        if cfg != expected_cfg:
            raise B3Error("existing B3 config is not byte-equivalent to deterministic operational-only transformation")
        if (manifest.get("source_b2_config_sha256") != sha_file(old_cfg_path)
                or manifest.get("base_config_sha256") != sha_file(base.BASE_CONFIG)
                or manifest.get("schedule_manifest_sha256") != sha_file(B3_SCHEDULE)
                or manifest.get("train_parquet_sha256") != sha_file(B3_PARQUET)
                or manifest.get("changed_paths") != sorted(expected_changed)):
            raise B3Error("existing B3 config manifest bindings differ from exact source inputs")
    else:
        if B3_PLAN.exists() or B3_CLAIM.exists() or B3_RUN.exists():
            raise B3Error("cannot materialize absent config after B3 plan/run/claim exists")
        cfg = expected_cfg
        changed = _deep_diffs(json.loads(base.BASE_CONFIG.read_text(encoding="utf-8")), cfg)
        expected = set(base.EXPECTED_CHANGED_CONFIG_PATHS)
        if changed != expected:
            raise B3Error(f"B3 config differs outside the frozen operational pointers: {sorted(changed ^ expected)}")
        # Core scientific values remain exactly those already frozen for Arm B.
        checks = {
            "M0_path": cfg["trainer"]["policy"]["model"]["path"] == old_cfg["trainer"]["policy"]["model"]["path"],
            "seed17": cfg["trainer"]["seed"] == 17,
            "updates20": cfg["trainer"]["epochs"] == 1 and cfg["trainer"]["train_batch_size"] == 4,
            "lr1e-6": cfg["trainer"]["policy"]["optimizer_config"]["lr"] == 1e-6,
            "temperature0.7": cfg["generator"]["sampling_params"]["temperature"] == 0.7,
            "top_p0.95": cfg["generator"]["sampling_params"]["top_p"] == 0.95,
            "kl0.001": cfg["trainer"]["algorithm"]["kl_loss_coef"] == 0.001,
            "tp4_sp2": cfg["generator"]["inference_engine_tensor_parallel_size"] == 4 and cfg["trainer"]["policy"]["sequence_parallel_size"] == 2,
            "H8_4rollouts": cfg["generator"]["max_turns"] == 8 and cfg["generator"]["n_samples_per_prompt"] == 4,
            "no_resume": cfg["trainer"]["resume_mode"] == "none" and cfg["trainer"]["resume_path"] is None,
            "no_intermediate_ckpt": cfg["trainer"]["ckpt_interval"] == 0 and cfg["trainer"]["hf_save_interval"] == -1,
            "final_export_only": cfg["trainer"]["turn_credit"]["save_final_export"] is True,
            "pure_grpo": cfg["trainer"]["algorithm"]["advantage_estimator"] == "grpo" and cfg["trainer"]["terminal_rlsd"]["enabled"] is False,
            "B3_parquet": cfg["data"]["train_data"] == [str(B3_PARQUET)],
        }
        if not all(checks.values()):
            raise B3Error(f"B3 scientific config check failed: {checks}")
        manifest = {
            "schema": "task88-arm-b-v3-operational-config-manifest-v1",
            "arm": "B-v3",
            "source_b2_config_sha256": sha_file(old_cfg_path),
            "base_config_sha256": sha_file(base.BASE_CONFIG),
            "schedule_manifest_sha256": sha_file(B3_SCHEDULE),
            "train_parquet_sha256": sha_file(B3_PARQUET),
            "changed_paths": sorted(changed),
            "changed_paths_from_task86_base": sorted(changed),
            "scientific_fields_unchanged_from_b2": checks,
            "model_calls": 0,
            "optimizer_updates": 0,
        }
        B3_CONFIG_DIR.mkdir(parents=True, exist_ok=False)
        _write_json_exclusive(B3_CONFIG, cfg)
        _write_json_exclusive(B3_CONFIG_MANIFEST, manifest)
    if cfg["data"]["train_data"] != [str(B3_PARQUET)]:
        raise B3Error("existing B3 config is not bound to the frozen B3 Parquet")
    changed = _deep_diffs(json.loads(base.BASE_CONFIG.read_text(encoding="utf-8")), cfg)
    if changed != set(base.EXPECTED_CHANGED_CONFIG_PATHS):
        raise B3Error(f"existing B3 config has unexpected changed fields: {sorted(changed)}")
    config_sha = sha_file(B3_CONFIG)
    manifest_sha = sha_file(B3_CONFIG_MANIFEST)
    # The original B2 runner's verifier is reused with these B3-owned files.
    # Its expected values are rebound only in this in-memory adapter module.
    base.EXPECTED_CONFIG_FILE_SHA["B"] = config_sha
    base.EXPECTED_CONFIG_MANIFEST_SHA["B"] = manifest_sha
    base.EXPECTED_CONFIG_CANONICAL_SHA["B"] = canonical_sha(cfg)
    return config_sha, manifest_sha, canonical_sha(cfg)


def _active_process_snapshot() -> list[dict[str, Any]]:
    result = subprocess.run(["ps", "-eo", "pid=,args="], check=True, capture_output=True, text=True, timeout=10)
    active: list[dict[str, Any]] = []
    for line in result.stdout.splitlines():
        parts = line.strip().split(None, 1)
        if len(parts) != 2 or not parts[0].isdigit():
            continue
        pid, command = int(parts[0]), parts[1]
        if pid == os.getpid():
            continue
        executable = Path(command.split(None, 1)[0]).name.casefold()
        if executable not in {"python", "python3"}:
            continue
        markers = (
            "turn_credit_pilot_train.py", "task88_runner_bv2.py --mode worker",
            "task88_bv3_runner.py --mode worker", "raylet", "vllm", "VllmEngine",
        )
        if any(marker in command for marker in markers):
            active.append({"pid": pid, "command": command[:1000]})
    return active


def _load_base() -> Any:
    if not B2_RUNNER_PATH.is_file() or sha_file(B2_RUNNER_PATH) != B2_RUNNER_SHA256:
        raise B3Error("immutable B2 runtime runner missing or changed")
    spec = importlib.util.spec_from_file_location("task88_bv2_base_for_bv3", B2_RUNNER_PATH)
    if spec is None or spec.loader is None:
        raise B3Error("cannot import immutable B2 runtime helper")
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module
    spec.loader.exec_module(module)
    return module


def _paths(base: Any) -> dict[str, Path]:
    return {
        "plan": B3_PLAN,
        "preflight": B3_PREFLIGHT,
        "authorization": B3_AUTH,
        "run": B3_RUN,
        "claim": B3_CLAIM,
        "config": B3_CONFIG,
        "config_manifest": B3_CONFIG_MANIFEST,
        "schedule": B3_SCHEDULE,
        "parquet": B3_PARQUET,
        "model": base.M0_ROOT,
        "model_source": base.M0_ROOT,
        "updates": UPDATES,
        "rollouts": ROLLOUT_SLOTS,
    }


def _configure_base(base: Any) -> None:
    base.ROOT = ROOT
    base.AUTH_ISSUE = B3_AUTH_ISSUE
    base.arm_paths = lambda arm: _paths(base) if str(arm).upper() == "B" else (_ for _ in ()).throw(B3Error("B3 runner only accepts arm B"))
    base.SCHEDULE_FILES["B"] = B3_SCHEDULE
    base.PARQUETS["B"] = B3_PARQUET
    base.CONFIGS["B"] = B3_CONFIG
    base.CONFIG_MANIFESTS["B"] = B3_CONFIG_MANIFEST
    base.EXPECTED_SCHEDULE_FILE_SHA["B"] = B3_SCHEDULE_SHA256
    base.EXPECTED_PARQUET_SHA["B"] = B3_PARQUET_SHA256
    base.EXPECTED_CHANGED_CONFIG_PATHS = set(base.EXPECTED_CHANGED_CONFIG_PATHS)
    base.ENTRYPOINT_SHIM = base.B2_RUNTIME / "task83_frozen_n20_grpo_entrypoint.py"
    base.RAY_IMPORT_GATE_SCRIPT = base.B2_RUNTIME / "task88_ray_import_gate_v7.py"
    base.RAY_IMPORT_GATE = ROOT / "status/arm_b_v2/TASK88_RAY_IMPORT_GATE_V7.json"
    base._verify_schedule = lambda arm, pf: verify_b3_schedule(base, arm, pf)


def _read_task86_records(base: Any, pf: Any) -> tuple[list[str], dict[str, str], dict[str, str], list[list[str]]]:
    import pyarrow.parquet as pq

    split_path = TASK86 / "manifests/task86_split_eval_manifest.json"
    schedule_path = TASK86 / "manifests/TASK86_GRPO_SCHEDULE_RECOVERY03.json"
    parquet_path = TASK86 / "data/grpo_train10_schedule_seed17_recovery03.parquet"
    if sha_file(split_path) != EXPECTED_TASK86_SPLIT_SHA or sha_file(schedule_path) != EXPECTED_TASK86_SCHEDULE_SHA or sha_file(parquet_path) != EXPECTED_TASK86_PARQUET_SHA:
        raise B3Error("frozen Task86 train split/schedule/parquet identity changed")
    split = json.loads(split_path.read_text(encoding="utf-8"))
    task_schedule = json.loads(schedule_path.read_text(encoding="utf-8"))
    split_body = {key: value for key, value in task_schedule.items() if key != "canonical_sha256"}
    if canonical_sha(split_body) != task_schedule.get("canonical_sha256"):
        raise B3Error("Task86 schedule canonical identity mismatch")
    task_ids = split.get("train_task_ids")
    schedule_ids = task_schedule.get("task86_train_task_ids_in_frozen_order")
    if not isinstance(task_ids, list) or task_ids != schedule_ids or len(task_ids) != 10 or len(set(task_ids)) != 10:
        raise B3Error("Task86 frozen task order mismatch")
    eval_manifest_path = TASK86 / "manifests/task86_m0_m2_eval_manifest_v1.json"
    eval_obj = json.loads(eval_manifest_path.read_text(encoding="utf-8"))
    eval_ids = set((json.loads(split_path.read_text(encoding="utf-8"))).get("heldout_eval_task_ids", []))
    if len(eval_obj.get("entries", [])) != 40 or set(task_ids) & eval_ids:
        raise B3Error("Task88 train/DEV separation or 40-slot DEV identity failed")
    rows = pq.read_table(parquet_path).to_pylist()
    entries = task_schedule.get("entries", [])
    by_task: dict[str, list[dict[str, Any]]] = {}
    task_hashes: dict[str, str] = {}
    sif_hashes: dict[str, str] = {}
    for row, entry in zip(rows, entries, strict=True):
        task = str((row.get("extra_info") or {}).get("task_id") or "")
        if task != entry.get("task_id") or task not in task_ids:
            raise B3Error("Task86 source Parquet order/task identity mismatch")
        digest = pf._task86_input_sha256(row)
        if digest != entry.get("task_input_sha256"):
            raise B3Error(f"Task86 frozen input hash mismatch for {task}")
        task_hashes[task] = digest
        sif = Path(str(entry["sif_path"]))
        if not sif.is_file() or sif.is_symlink() or sha_file(sif) != entry.get("sif_sha256"):
            raise B3Error(f"Task86 verified SIF identity mismatch for {task}")
        sif_hashes[task] = str(entry["sif_sha256"])
        by_task.setdefault(task, []).append(entry)
    if set(by_task) != set(task_ids) or any(len(by_task[t]) != 2 for t in task_ids):
        raise B3Error("each frozen Task86 train task must have exactly two source rows")
    task86_updates = task_schedule.get("entries")
    groups = []
    for update in range(1, 6):
        group = [str(e["task_id"]) for e in task86_updates if int(e.get("update", -1)) == update]
        if len(group) != 4 or len(set(group)) != 4:
            raise B3Error(f"Task86 frozen update {update} is not four unique tasks")
        groups.append(group)
    expected_groups = [groups[(idx % 5)] for idx in range(UPDATES)]
    return task_ids, task_hashes, sif_hashes, expected_groups


def verify_b3_schedule(base: Any, arm: str, pf: Any) -> dict[str, Any]:
    import pyarrow.parquet as pq

    if str(arm).upper() != "B":
        raise B3Error("B3 schedule verifier only accepts arm B")
    if sha_file(B3_SCHEDULE) != B3_SCHEDULE_SHA256 or sha_file(B3_PARQUET) != B3_PARQUET_SHA256:
        raise B3Error("B3 schedule/Parquet file identity mismatch")
    manifest = json.loads(B3_SCHEDULE.read_text(encoding="utf-8"))
    if (manifest.get("schema") != "task88-arm-b-v3-sequential-production-loader-schedule-v1"
            or manifest.get("status") != "TASK88_B_V3_CPU_SCHEDULE_GATE_PASS"
            or manifest.get("arm") != "B-v3"
            or manifest.get("model_source_tree_sha256") != EXPECTED_M0_TREE_SHA
            or manifest.get("base_seed") != 17
            or manifest.get("logical_optimizer_updates") != UPDATES
            or manifest.get("prompts_per_update") != PROMPTS_PER_UPDATE
            or manifest.get("rollouts_per_prompt") != ROLLOUTS_PER_PROMPT
            or manifest.get("fresh_rollout_slots") != ROLLOUT_SLOTS):
        raise B3Error("B3 manifest identity or scientific budget mismatch")
    task_ids, task_hashes, sif_hashes, expected_groups = _read_task86_records(base, pf)
    if manifest.get("task_ids_in_task86_frozen_order") != task_ids:
        raise B3Error("B3 Task IDs/order differ from frozen Task86 TRAIN split")
    if manifest.get("task_occurrences") != {task: 8 for task in task_ids}:
        raise B3Error("B3 task occurrence balance mismatch")
    if manifest.get("task_input_sha256_by_id") != task_hashes or manifest.get("sif_sha256_by_id") != sif_hashes:
        raise B3Error("B3 prompt/environment or SIF hashes differ from frozen Task86 inputs")
    contract = manifest.get("production_loader_contract", {})
    exact_contract = {
        "trainer_class": "TurnCreditTrainer(Task83 TurnCreditTrainerMixin, pinned RayPPOTrainer)",
        "loader_method_owner": "Task83 TurnCreditTrainerMixin.build_dataloader",
        "loader_class": "torchdata.stateful_dataloader.StatefulDataLoader",
        "shuffle": False, "num_workers": 0, "batch_size": 4, "drop_last": True,
        "dataloader_seed": 17, "dataset_class": "skyrl_train.dataset.dataset.PromptDataset",
        "dataset_filter_preserves_source_order": True, "real_qwen_tokenizer": True,
        "max_prompt_length": 36608,
    }
    mismatches = {key: (contract.get(key), value) for key, value in exact_contract.items() if contract.get(key) != value}
    if mismatches:
        raise B3Error(f"B3 production DataLoader contract mismatch: {mismatches}")
    cpu = manifest.get("cpu_verification", {})
    required_true = (
        "production_loader_actual_groups_match_all_20",
        "production_loader_actual_schedule_update_matches_1_to_20",
        "stale_identity_fields_absent", "real_tokenizer_loaded",
    )
    if any(cpu.get(key) is not True for key in required_true):
        raise B3Error("B3 actual production loader replay was not a complete PASS")
    expected_counts = {
        "production_dataset_rows": 80,
        "production_dataloader_batches": 20,
        "production_loader_task_group_count": 20,
        "b3_actual_production_runtime_slots": 320,
        "b3_runtime_key_unique_count": 320,
        "b3_runtime_key_duplicate_count": 0,
        "b3_fully_qualified_runtime_paths_unique_count": 320,
        "b3_existing_runtime_paths": 0,
        "b3_rollout_seed_unique_count_for_8_turn_horizon": 2560,
        "base_seed_unchanged": 17,
        "b2_negative_fixture_runtime_key_duplicate_count": 212,
        "model_calls": 0, "generation_requests": 0, "rollouts": 0,
        "optimizer_updates": 0, "critic_calls": 0, "teacher_calls": 0,
        "endpoint_evaluations": 0, "claim_created": False, "run_root_created": False,
        "cuda_initialized": False, "cuda_device_count_visible": 0,
        "model_weights_loaded": False, "ray_workers_started": False, "vllm_started": False,
    }
    bad = {key: (cpu.get(key), expected) for key, expected in expected_counts.items() if cpu.get(key) != expected}
    if bad:
        raise B3Error(f"B3 CPU verification evidence mismatch: {bad}")
    if cpu.get("b3_base_update_ids") != list(range(1, 21)):
        raise B3Error("B3 schedule update IDs are not exactly 1..20")
    if cpu.get("b2_first_runtime_key_collision") != {
        "key": [4, "task_000000_4ad2b6d1", 0], "first_batch": 2, "duplicate_batch": 3
    }:
        raise B3Error("B2 negative fixture did not reproduce the recorded first collision")
    if contract.get("shuffle") is not False or contract.get("num_workers") != 0:
        raise B3Error("B3 must bind to the actual sequential Task83 Mixin loader")
    if manifest.get("source_hashes", {}).get("candidate_parquet_sha256") != B3_PARQUET_SHA256:
        raise B3Error("B3 manifest does not bind the inspected training Parquet")
    if manifest.get("source_hashes", {}).get("builder_script_sha256") != B3_BUILDER_SHA256 or sha_file(B3_BUILDER_PATH) != B3_BUILDER_SHA256:
        raise B3Error("B3 schedule builder identity mismatch")
    if (manifest.get("source_hashes", {}).get("B2_parquet_sha256") != EXPECTED_B2_PARQUET_SHA
            or manifest.get("source_hashes", {}).get("B2_schedule_sha256") != EXPECTED_B2_SCHEDULE_SHA
            or manifest.get("source_hashes", {}).get("B2_plan_canonical_sha256") != EXPECTED_B2_PLAN_CANONICAL_SHA):
        raise B3Error("B3 manifest does not bind the sealed B2 failure inputs")

    rows = pq.read_table(B3_PARQUET).to_pylist()
    row_map = manifest.get("source_row_map", [])
    if len(rows) != 80 or len(row_map) != 80:
        raise B3Error("B3 row/map count must be exactly 80")
    observed_groups: list[list[str]] = []
    occurrences = {task: 0 for task in task_ids}
    for update in range(1, UPDATES + 1):
        start = (update - 1) * PROMPTS_PER_UPDATE
        rows_u = rows[start:start + PROMPTS_PER_UPDATE]
        map_u = row_map[start:start + PROMPTS_PER_UPDATE]
        ids: list[str] = []
        for prompt_slot, (row, mapping) in enumerate(zip(rows_u, map_u, strict=True)):
            extra = row.get("extra_info") or {}
            task_id = str(extra.get("task_id") or "")
            ids.append(task_id)
            if (mapping.get("logical_update") != update or mapping.get("physical_row") != start + prompt_slot
                    or mapping.get("prompt_slot") != prompt_slot or mapping.get("task_id") != task_id
                    or extra.get("schedule_update") != update or extra.get("seed", 17) != 17
                    or any(extra.get(key) is not None for key in STALE_IDENTITY_FIELDS)
                    or row.get("env_class") != "termigen_formal_v23_h8_screen"):
                raise B3Error(f"B3 row identity mismatch at update={update}, slot={prompt_slot}")
            if pf._task86_input_sha256(row) != task_hashes.get(task_id):
                raise B3Error(f"B3 frozen task/environment content changed for {task_id}")
            if mapping.get("task_input_sha256") != task_hashes.get(task_id) or mapping.get("sif_sha256") != sif_hashes.get(task_id):
                raise B3Error(f"B3 manifest row binding mismatch for {task_id}")
            occurrences[task_id] += 1
        if ids != expected_groups[update - 1] or len(set(ids)) != 4:
            raise B3Error(f"B3 actual Parquet task group differs from frozen deterministic group {update}")
        observed_groups.append(ids)
    if occurrences != {task: 8 for task in task_ids}:
        raise B3Error("B3 observed task occurrence counts mismatch")
    if base.sha_file(base.EVAL_MANIFEST) != base.EXPECTED_EVAL_MANIFEST_SHA:
        raise B3Error("Task86 frozen DEV manifest identity mismatch")
    eval_obj = json.loads(base.EVAL_MANIFEST.read_text(encoding="utf-8"))
    if len(eval_obj.get("entries", [])) != 40 or [int(e.get("order", -1)) for e in eval_obj["entries"]] != list(range(40)):
        raise B3Error("Task86 DEV manifest must be the frozen 40-slot sequence")
    if B3_RUN.exists() or B3_RUN.is_symlink() or B3_CLAIM.exists() or B3_CLAIM.is_symlink():
        raise B3Error("B3 run root/claim already exists; never reuse or retry")
    if B3_PLAN.exists() and B3_CLAIM.exists():
        raise B3Error("B3 plan and consumed claim both exist")
    if B3_STATUS.exists() and B3_STATUS.is_symlink():
        raise B3Error("B3 status root must not be symlinked")
    sampler_contract = {
        "actual_loader_replay_matches_frozen_groups": True,
        "shuffle": False, "seed": 17, "batch_size": 4, "num_workers": 0,
        "loader_method_owner": contract["loader_method_owner"],
        "loader_class": contract["loader_class"],
    }
    return {
        "schedule_file_sha256": sha_file(B3_SCHEDULE),
        "schedule_canonical_sha256": canonical_sha(manifest),
        "train_parquet_sha256": sha_file(B3_PARQUET),
        "prompt_rows": len(rows), "updates": UPDATES, "rollout_slots": ROLLOUT_SLOTS,
        "task_ids": task_ids, "task_occurrences": occurrences,
        "task_input_sha256_by_id": task_hashes,
        "sif_checks": [
            {"task_id": task, "path": next(e["sif_path"] for e in json.loads((TASK86 / "manifests/TASK86_GRPO_SCHEDULE_RECOVERY03.json").read_text())["entries"] if e["task_id"] == task), "sha256": sif_hashes[task]}
            for task in task_ids
        ],
        "sampler_contract": sampler_contract,
        "dev_manifest_sha256": base.sha_file(base.EVAL_MANIFEST),
        "dev_slot_count": 40, "train_dev_disjoint": True,
        "actual_groups": observed_groups,
    }


def configure() -> Any:
    base = _load_base()
    _configure_base(base)
    return base


def verify_inputs(base: Any, include_resources: bool) -> dict[str, Any]:
    config_sha, config_manifest_sha, config_canonical_sha = ensure_b3_config(base)
    if sha_file(Path(__file__).resolve()) == "":
        raise B3Error("cannot hash B3 runner")
    static = base._verify_inputs("B", include_resources=include_resources)
    if static["config"]["config_file_sha256"] != config_sha or static["config"]["config_manifest_sha256"] != config_manifest_sha or static["config"]["config_canonical_sha256"] != config_canonical_sha:
        raise B3Error("B3 config identity differs between builder and frozen Task88 verifier")
    static["source"].update({
        "task88_bv3_runner_path": str(Path(__file__).resolve()),
        "task88_bv3_runner_sha256": sha_file(Path(__file__).resolve()),
        "task88_bv3_schedule_manifest_path": str(B3_SCHEDULE),
        "task88_bv3_schedule_manifest_sha256": sha_file(B3_SCHEDULE),
        "task88_bv3_schedule_builder_path": str(B3_BUILDER_PATH),
        "task88_bv3_schedule_builder_sha256": sha_file(B3_BUILDER_PATH),
        "task88_bv3_parquet_sha256": sha_file(B3_PARQUET),
        "task88_bv3_config_sha256": config_sha,
        "task88_bv3_config_manifest_sha256": config_manifest_sha,
        "task88_bv2_runner_path": str(B2_RUNNER_PATH),
        "task88_bv2_runner_sha256": sha_file(B2_RUNNER_PATH),
    })
    active_processes = _active_process_snapshot()
    if active_processes:
        raise B3Error(f"active Task83/Task88/Ray/vLLM process prevents B3 preparation: {active_processes[:8]}")
    if include_resources:
        static["resource_snapshot"]["active_relevant_processes"] = active_processes
    return static


def _load_plan(base: Any) -> dict[str, Any]:
    if not B3_PLAN.is_file() or B3_PLAN.is_symlink():
        raise B3Error("B3 execution plan missing or indirect")
    plan = json.loads(B3_PLAN.read_text(encoding="utf-8"))
    claimed = plan.pop("plan_sha256", None)
    observed = canonical_sha(plan)
    plan["plan_sha256"] = claimed
    if claimed != observed or plan.get("schema") != B3_PLAN_SCHEMA or plan.get("arm") != "B":
        raise B3Error("B3 plan self-hash/schema/arm mismatch")
    return plan


def prepare(base: Any) -> dict[str, Any]:
    p = _paths(base)
    if B3_PLAN.exists() or B3_PLAN.is_symlink() or B3_PREFLIGHT.exists() or B3_CLAIM.exists():
        raise B3Error("B3 plan/preflight/claim path already exists; do not overwrite")
    static = verify_inputs(base, include_resources=True)
    task86_runner, _pf = base._task86_modules()
    env, env_audit = base._make_environment("B", task86_runner, static["source"], B3_RUN)
    plan = {
        "schema": B3_PLAN_SCHEMA,
        "arm": "B",
        "campaign_label": "B-v3-fresh-M0-pure-GRPO",
        "authorization_source": B3_AUTH_ISSUE,
        "created_unix": time.time(),
        "run_root": str(B3_RUN), "claim_path": str(B3_CLAIM),
        "config_path": str(B3_CONFIG.resolve(strict=True)),
        "config_sha256": static["config"]["config_file_sha256"],
        "config_manifest_sha256": static["config"]["config_manifest_sha256"],
        "schedule_manifest_path": str(B3_SCHEDULE.resolve(strict=True)),
        "schedule_manifest_sha256": static["schedule"]["schedule_file_sha256"],
        "train_parquet_path": str(B3_PARQUET.resolve(strict=True)),
        "train_parquet_sha256": static["schedule"]["train_parquet_sha256"],
        "model": static["model"], "model_compatibility": static["model_compatibility"],
        "source": static["source"], "ray_child_gate": static["ray_child_gate"],
        "resource_snapshot_at_prepare": static["resource_snapshot"],
        "resolved_config_canonical_sha256": static["config"]["config_canonical_sha256"],
        "expected_updates": UPDATES, "expected_rollout_slots": ROLLOUT_SLOTS,
        "max_generation_requests": None,
        "resume_mode": "none", "no_retry_or_resume": True,
        "checkpoint_policy": "no intermediate checkpoint; final HF export only",
        "trainer_argv": [str(base.PINNED_PYTHON), str(base.TASK83_TRAIN), "--resolved-config", str(B3_CONFIG.resolve(strict=True))],
        "worker_argv": [str(base.PINNED_PYTHON), str(Path(__file__).resolve()), "--mode", "worker", "--plan", str(B3_PLAN)],
        "working_directory": str(base.TASK83_EXEC),
        "parent_environment": env,
        "environment_audit": env_audit,
        "counts_before_execution": {"model_calls": 0, "generation_requests": 0, "rollouts": 0,
                                     "optimizer_updates": 0, "critic_calls": 0, "teacher_forwards": 0,
                                     "dev_trajectories": 0},
    }
    plan["plan_sha256"] = canonical_sha(plan)
    digest = write_exclusive(B3_PLAN, plan)
    return {"status": "TASK88_B_V3_PLAN_PREPARED_NO_CLAIM", "plan_sha256": plan["plan_sha256"],
            "plan_file_sha256": digest, "expected_updates": UPDATES, "expected_rollout_slots": ROLLOUT_SLOTS,
            "claim_created": False, "run_root_created": False, "counts": plan["counts_before_execution"]}


def preflight(base: Any) -> dict[str, Any]:
    plan = _load_plan(base)
    static = verify_inputs(base, include_resources=True)
    if plan["source"].get("task88_bv3_runner_sha256") != sha_file(Path(__file__).resolve()):
        raise B3Error("B3 runner SHA differs from immutable plan")
    for key, expected in (("config_sha256", static["config"]["config_file_sha256"]),
                          ("config_manifest_sha256", static["config"]["config_manifest_sha256"]),
                          ("schedule_manifest_sha256", static["schedule"]["schedule_file_sha256"]),
                          ("train_parquet_sha256", static["schedule"]["train_parquet_sha256"])):
        if plan.get(key) != expected:
            raise B3Error(f"B3 plan binding changed for {key}")
    for key in ("model", "model_compatibility", "source", "ray_child_gate"):
        if plan.get(key) != static[key]:
            raise B3Error(f"B3 plan source/input binding changed for {key}")
    if B3_RUN.exists() or B3_CLAIM.exists():
        raise B3Error("B3 preflight found a run/claim; do not duplicate")
    report = {"status": "TASK88_B_V3_PREFLIGHT_PASS_PENDING_ONE_SHOT_DISPATCH",
              "plan_sha256": plan["plan_sha256"], "static_identity": static,
              "fresh_resource_snapshot": static["resource_snapshot"],
              "claim_created": False, "run_root_created": False,
              "model_calls": 0, "generation_requests": 0, "rollouts": 0,
              "optimizer_updates": 0, "critic_calls": 0, "teacher_forwards": 0,
              "dev_trajectories": 0, "created_unix": time.time()}
    digest = write_exclusive(B3_PREFLIGHT, report)
    report["preflight_file_sha256"] = digest
    return report


def materialize_auth(base: Any) -> dict[str, Any]:
    plan = _load_plan(base)
    if not B3_PREFLIGHT.is_file() or B3_AUTH.exists() or B3_CLAIM.exists() or B3_RUN.exists():
        raise B3Error("a fresh B3 preflight is required and auth/run/claim must be absent")
    pf = json.loads(B3_PREFLIGHT.read_text(encoding="utf-8"))
    if pf.get("status") != "TASK88_B_V3_PREFLIGHT_PASS_PENDING_ONE_SHOT_DISPATCH" or pf.get("plan_sha256") != plan["plan_sha256"]:
        raise B3Error("B3 preflight does not authorize this exact plan")
    auth = {"status": B3_AUTH_STATUS, "issue": B3_AUTH_ISSUE, "arm": "B",
            "plan_sha256": plan["plan_sha256"], "expected_updates": UPDATES,
            "expected_rollout_slots": ROLLOUT_SLOTS, "no_retry_or_resume": True,
            "created_unix": time.time()}
    digest = write_exclusive(B3_AUTH, auth)
    return {"status": "TASK88_B_V3_AUTH_MATERIALIZED_FROM_CONDITIONAL_ISSUE_AUTHORITY",
            "authorization_path": str(B3_AUTH), "authorization_sha256": digest,
            "plan_sha256": plan["plan_sha256"], "claim_created": False}


def _validate_auth(plan: dict[str, Any], auth: dict[str, Any], expected_sha: str) -> None:
    raw = (json.dumps(auth, sort_keys=True, indent=2, ensure_ascii=False) + "\n").encode("utf-8")
    if hashlib.sha256(raw).hexdigest() != expected_sha:
        raise B3Error("B3 authorization bytes differ from caller-confirmed SHA")
    if (auth.get("status") != B3_AUTH_STATUS or auth.get("issue") != B3_AUTH_ISSUE
            or auth.get("arm") != "B" or auth.get("plan_sha256") != plan.get("plan_sha256")
            or auth.get("expected_updates") != UPDATES or auth.get("expected_rollout_slots") != ROLLOUT_SLOTS
            or auth.get("no_retry_or_resume") is not True):
        raise B3Error("B3 authorization contract mismatch")


def dispatch_once(base: Any, confirmed_plan_sha: str, confirmed_auth_sha: str) -> dict[str, Any]:
    plan = _load_plan(base)
    if plan["plan_sha256"] != confirmed_plan_sha:
        raise B3Error("confirmed plan SHA mismatch")
    auth = json.loads(B3_AUTH.read_text(encoding="utf-8"))
    _validate_auth(plan, auth, confirmed_auth_sha)
    saved = json.loads(B3_PREFLIGHT.read_text(encoding="utf-8"))
    if saved.get("status") != "TASK88_B_V3_PREFLIGHT_PASS_PENDING_ONE_SHOT_DISPATCH" or saved.get("plan_sha256") != plan["plan_sha256"]:
        raise B3Error("B3 fresh preflight is absent or bound to a different plan")
    static = verify_inputs(base, include_resources=True)
    if (static["model"] != plan["model"] or static["source"] != plan["source"]
            or static["schedule"]["schedule_file_sha256"] != plan["schedule_manifest_sha256"]
            or static["config"]["config_file_sha256"] != plan["config_sha256"]):
        raise B3Error("B3 dispatch identity differs from sealed plan")
    if static["resource_snapshot"]["disk_free_bytes"] < DISK_RESERVE_BYTES + POST_RUN_FREE_BYTES:
        raise B3Error("B3 disk guard failed at dispatch")
    if B3_RUN.exists() or B3_RUN.is_symlink() or B3_CLAIM.exists() or B3_CLAIM.is_symlink():
        raise B3Error("B3 output/claim already exists; never retry or resume")

    B3_RUN.parent.mkdir(parents=True, exist_ok=True)
    B3_RUN.mkdir(mode=0o700, exist_ok=False)
    for name in ("logs", "metrics", "checkpoints", "exports", "home", "tmp", "cache", "runtime"):
        (B3_RUN / name).mkdir(mode=0o700)
    (B3_RUN / "metrics/source_imports").mkdir(mode=0o700)
    stdout_path = B3_RUN / "logs/trainer.stdout.log"
    stderr_path = B3_RUN / "logs/trainer.stderr.log"
    for path in (stdout_path, stderr_path):
        fd = os.open(path, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600)
        os.close(fd)
    intent = {"status": "TASK88_B_V3_DISPATCH_INTENT_CLAIM_NEXT_POPEN",
              "plan_sha256": plan["plan_sha256"], "authorization_sha256": confirmed_auth_sha,
              "worker_argv": plan["worker_argv"], "created_unix": time.time(),
              "model_calls": 0, "optimizer_updates": 0}
    write_exclusive(B3_RUN / "DISPATCH_INTENT.json", intent)
    env = dict(plan["parent_environment"])
    env["TASK83_PLAN_SHA256"] = plan["plan_sha256"]
    env["TASK88_BV3_RUNNER_SHA256"] = plan["source"]["task88_bv3_runner_sha256"]
    out = stdout_path.open("ab", buffering=0)
    err = stderr_path.open("ab", buffering=0)
    claim = {"status": B3_CLAIM_STATUS, "arm": "B", "campaign_label": "B-v3-fresh-M0-pure-GRPO",
             "issue_authorization": B3_AUTH_ISSUE, "authorization_sha256": confirmed_auth_sha,
             "execution_plan_sha256": plan["plan_sha256"], "resolved_config_sha256": plan["config_sha256"],
             "schedule_manifest_sha256": plan["schedule_manifest_sha256"],
             "train_parquet_sha256": plan["train_parquet_sha256"],
             "model_source_tree_sha256": EXPECTED_M0_TREE_SHA,
             "expected_updates": UPDATES, "expected_rollout_slots": ROLLOUT_SLOTS,
             "resume_mode": "none", "no_retry_or_resume": True,
             "model_calls_before_dispatch": 0, "optimizer_updates_before_dispatch": 0,
             "consumed_unix": time.time()}
    write_exclusive(B3_CLAIM, claim)
    # Irreversible one-shot boundary: the very next operation starts the worker.
    try:
        child = subprocess.Popen(plan["worker_argv"], cwd=plan["working_directory"], env=env,
                                 stdin=subprocess.DEVNULL, stdout=out, stderr=err,
                                 shell=False, close_fds=True, start_new_session=True)
    except BaseException:
        out.close()
        err.close()
        raise
    out.close()
    err.close()
    receipt = {"status": "TASK88_B_V3_POPEN_RETURNED_PID_DURABLE", "pid": int(child.pid),
               "plan_sha256": plan["plan_sha256"], "claim_path": str(B3_CLAIM),
               "stdout_path": str(stdout_path), "stderr_path": str(stderr_path),
               "created_unix": time.time(), "terminal": False,
               "counter_semantics": "dispatch snapshot only"}
    write_exclusive(B3_RUN / "DISPATCH_RETURNED.json", receipt)
    write_exclusive(B3_RUN / "MONITOR_PLAN.json", {
        "pid": int(child.pid), "plan_sha256": plan["plan_sha256"],
        "poll_paths": [str(B3_RUN / "WORKER_BOOT.json"), str(B3_RUN / "WORKER_EXIT.json"),
                       str(B3_RUN / "metrics/accounting.jsonl"), str(stdout_path), str(stderr_path)],
        "rules": ["no retry/resume after claim", "missing PID is not completion evidence"]})
    return receipt


def worker(base: Any, plan_path: Path) -> None:
    plan = json.loads(plan_path.read_text(encoding="utf-8"))
    claimed = plan.pop("plan_sha256", None)
    observed = canonical_sha(plan)
    plan["plan_sha256"] = claimed
    if claimed != observed or plan.get("schema") != B3_PLAN_SCHEMA or plan.get("arm") != "B":
        raise B3Error("B3 worker plan hash/schema/arm mismatch")
    if plan.get("source", {}).get("task88_bv3_runner_sha256") != sha_file(Path(__file__).resolve()):
        raise B3Error("B3 worker code differs from the frozen plan")
    claim = json.loads(B3_CLAIM.read_text(encoding="utf-8"))
    if (claim.get("status") != B3_CLAIM_STATUS or claim.get("execution_plan_sha256") != claimed
            or claim.get("schedule_manifest_sha256") != B3_SCHEDULE_SHA256
            or claim.get("train_parquet_sha256") != B3_PARQUET_SHA256
            or claim.get("no_retry_or_resume") is not True):
        raise B3Error("B3 worker does not have the exact consumed one-shot claim")
    if os.environ.get("TASK88_BV3_RUNNER_SHA256") != sha_file(Path(__file__).resolve()):
        raise B3Error("B3 worker environment does not bind its exact runner source")
    base.worker_main("B", plan_path)


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--mode", choices=("inspect", "prepare", "preflight", "materialize-auth", "dispatch", "worker"), required=True)
    parser.add_argument("--plan")
    parser.add_argument("--confirmed-plan-sha")
    parser.add_argument("--confirmed-auth-sha")
    args = parser.parse_args()
    base = configure()
    if args.mode == "inspect":
        static = verify_inputs(base, include_resources=True)
        print(json.dumps({"status": "TASK88_B_V3_STATIC_GATES_PASS_NO_CLAIM",
                          "static_identity": static, "claim_created": False,
                          "run_root_created": False}, sort_keys=True, indent=2))
    elif args.mode == "prepare":
        print(json.dumps(prepare(base), sort_keys=True, indent=2))
    elif args.mode == "preflight":
        print(json.dumps(preflight(base), sort_keys=True, indent=2))
    elif args.mode == "materialize-auth":
        print(json.dumps(materialize_auth(base), sort_keys=True, indent=2))
    elif args.mode == "dispatch":
        if not args.confirmed_plan_sha or not args.confirmed_auth_sha:
            raise B3Error("dispatch requires caller-confirmed plan and auth hashes")
        print(json.dumps(dispatch_once(base, args.confirmed_plan_sha, args.confirmed_auth_sha), sort_keys=True, indent=2))
    elif args.mode == "worker":
        if not args.plan or Path(args.plan).resolve(strict=True) != B3_PLAN.resolve(strict=True):
            raise B3Error("worker plan path is not the frozen B3 plan")
        worker(base, Path(args.plan))


if __name__ == "__main__":
    main()
