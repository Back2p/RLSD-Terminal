#!/usr/bin/env python3
"""Build and CPU-verify the Task88 B-v3 schedule without model execution.

This script writes only to the new Task88-owned B-v3 schedule directory. It
does not load model weights, initialize CUDA, launch Ray workers, generate
rollouts, or create a training claim/run root.
"""

from __future__ import annotations

import copy
import hashlib
import importlib.util
import json
import os
import sys
from collections import Counter, defaultdict
from pathlib import Path
from types import SimpleNamespace
from typing import Any


os.environ["CUDA_VISIBLE_DEVICES"] = ""
os.environ["HF_HUB_OFFLINE"] = "1"
os.environ["TRANSFORMERS_OFFLINE"] = "1"
os.environ["HF_HUB_DISABLE_TELEMETRY"] = "1"

TASK88 = Path("/mnt/data/ywj/task88_grpo_20261018")
TASK86 = Path("/mnt/data/ywj/task86_sft_grpo_20261018")
TASK86_BUNDLE = TASK86 / "recovery04_raychildfix"
TASK86_SCHEDULE = TASK86 / "manifests/TASK86_GRPO_SCHEDULE_RECOVERY03.json"
TASK86_PARQUET = TASK86 / "data/grpo_train10_schedule_seed17_recovery03.parquet"
TASK86_SPLIT = TASK86 / "manifests/task86_split_eval_manifest.json"
B2_SCHEDULE = TASK88 / "data/schedules/arm_b_schedule.json"
B2_PARQUET = TASK88 / "data/schedules/arm_b_train.parquet"
B2_PLAN = TASK88 / "status/arm_b_v2/ARM_B_V2_EXECUTION_PLAN.json"
TASK83_TRAINER = Path(
    "/mnt/data/ywj/formal_v23_monday_n36_pilot_20260926/recovery/post_incident_n20_20260927/"
    "training/seed17_n20_controlled_20260927/runtime/n20_exec/turn_credit_pilot_train.py"
)
SKYRL_ROOT = Path("/mnt/data/ywj/task83_sft_grpo_n20_seed17_20261017_source_v2/skyrl-train")
SKYRL_TRAINER = SKYRL_ROOT / "skyrl_train/trainer.py"
SKYRL_DATASET = SKYRL_ROOT / "skyrl_train/dataset/dataset.py"
M0_ROOT = Path("/mnt/data/ywj/task83_sft_cpu_audit_20261017/cpu_impl/status/sft_candidate1_qwen3_8b_merged_seed17")
MODE_AWARE = Path(
    "/mnt/data/ywj/formal_v23_monday_n36_pilot_20260926/execution_20260926_982f06d/"
    "repo/scripts/formal_v22_stage0a_action_format.py"
)
PINNED_PYTHON = Path("/mnt/data/ywj/rlsd_terminal_runtime08/venv/bin/python")
OUTPUT_ROOT = TASK88 / "data/schedules/arm_b_v3_20261018_r2"
CPU_CACHE_ROOT = TASK88 / "status/arm_b_v3_cpu_cache_20261018_r2"
EXPECTED = {
    "b2_parquet": "f5d0885c420fc5023d6e57d17ffb6a0abd4c36a723d054799b1375452bae2b46",
    "b2_schedule": "953cecbf8ff563a50ec202815934c66d1f0b857a6a0d03154007bc6f83336780",
    "b2_plan_file": "be5a7e1fecb635520d2f8c716a3a02bde7543f18c2c762c41cfd4e0a34449dbe",
    "b2_plan_canonical": "d54a9fd124510d093b897514057dc249d6d3d09d990b83eb4e6f5f41bfddfd22",
    "task86_schedule": "85567df8cab82f83cb1d308ce09f58a39137cb135afd7e1b263763eec7545e94",
    "task86_parquet": "5db4eeef935468be20da4499f44a16c2ae267d7805072c2269d55e4838bb7f5c",
    "task86_split": "b529ca5322cff1e7c7dfebf78075ab2a04cb4cc6e5efb953e5a7ec736d8a9b7e",
    "task83_trainer": "001068f670e98b5428860046adb99c990dee2f235b6ea385730d852074b37915",
    "skyrl_trainer": "504a125a078ed99e74c166ee6082be4f4fa4a4aa8379b91ef86f505b80494bdf",
    "skyrl_dataset": "11bfd419a085ff5044968570913f46f35542580465defa0bd854be7cabf4af5b",
    "mode_aware": "66eee97ccc3977e2d5b370bd2dd2ba6d4e599ffcfd4b1a64afa288a4a44da3c3",
    "m0_tree": "54d03d8193142a59c7ca05cc15cf504d64bd64d52583ebb340871bb4675e43db",
}
ROLLOUTS_PER_PROMPT = 4
UPDATES = 20
TRAIN_BATCH_SIZE = 4
BASE_SEED = 17
MAX_TURNS = 8
STALE_ROW_IDENTITY_FIELDS = ("runtime_root", "sample_index", "rollout_slot", "effective_seed", "journal_path")


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for block in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest()


def canonical_sha(value: Any) -> str:
    raw = json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=False).encode("utf-8")
    return hashlib.sha256(raw).hexdigest()


def require_sha(path: Path, expected: str, label: str) -> str:
    if not path.is_file() or path.is_symlink():
        raise RuntimeError(f"missing or indirect {label}: {path}")
    observed = sha256_file(path)
    if observed != expected:
        raise RuntimeError(f"{label} SHA mismatch: expected={expected} observed={observed}")
    return observed


def import_file(name: str, path: Path):
    spec = importlib.util.spec_from_file_location(name, path)
    if spec is None or spec.loader is None:
        raise RuntimeError(f"cannot import {path}")
    module = importlib.util.module_from_spec(spec)
    sys.modules[name] = module
    spec.loader.exec_module(module)
    return module


def frozen_inputs() -> tuple[dict[str, Any], list[dict[str, Any]], list[str], Any]:
    import pyarrow.parquet as pq

    for label, path_key, path in (
        ("B2 Parquet", "b2_parquet", B2_PARQUET),
        ("B2 schedule", "b2_schedule", B2_SCHEDULE),
        ("B2 plan file", "b2_plan_file", B2_PLAN),
        ("Task86 schedule", "task86_schedule", TASK86_SCHEDULE),
        ("Task86 Parquet", "task86_parquet", TASK86_PARQUET),
        ("Task86 split", "task86_split", TASK86_SPLIT),
        ("Task83 trainer", "task83_trainer", TASK83_TRAINER),
        ("SkyRL trainer", "skyrl_trainer", SKYRL_TRAINER),
        ("SkyRL PromptDataset", "skyrl_dataset", SKYRL_DATASET),
        ("ModeAwareTokenizer", "mode_aware", MODE_AWARE),
    ):
        require_sha(path, EXPECTED[path_key], label)

    b2_schedule = json.loads(B2_SCHEDULE.read_text(encoding="utf-8"))
    b2_plan = json.loads(B2_PLAN.read_text(encoding="utf-8"))
    task86_schedule = json.loads(TASK86_SCHEDULE.read_text(encoding="utf-8"))
    task86_split = json.loads(TASK86_SPLIT.read_text(encoding="utf-8"))
    task86_table = pq.read_table(TASK86_PARQUET)
    source_rows = task86_table.to_pylist()

    if b2_schedule.get("output_parquet_sha256") != EXPECTED["b2_parquet"]:
        raise RuntimeError("B2 schedule does not bind the inspected B2 Parquet")
    claimed_plan_sha = b2_plan.pop("plan_sha256", None)
    observed_plan_sha = canonical_sha(b2_plan)
    b2_plan["plan_sha256"] = claimed_plan_sha
    if claimed_plan_sha != EXPECTED["b2_plan_canonical"] or observed_plan_sha != claimed_plan_sha:
        raise RuntimeError("B2 canonical execution-plan identity mismatch")
    claim_path = Path(str(b2_plan.get("claim_path") or ""))
    if not claim_path.is_file():
        raise RuntimeError("consumed B2 claim evidence is missing")
    b2_claim = json.loads(claim_path.read_text(encoding="utf-8"))
    if b2_claim.get("execution_plan_sha256") != observed_plan_sha:
        raise RuntimeError("B2 immutable claim does not bind the inspected canonical plan")
    if b2_plan.get("train_parquet_sha256") != EXPECTED["b2_parquet"]:
        raise RuntimeError("B2 execution plan does not bind the inspected B2 Parquet")
    if b2_plan.get("schedule_manifest_sha256") != EXPECTED["b2_schedule"]:
        raise RuntimeError("B2 execution plan does not bind the inspected B2 schedule")
    entries = task86_schedule.get("entries")
    task_ids = task86_schedule.get("task86_train_task_ids_in_frozen_order")
    if not isinstance(entries, list) or len(entries) != 20 or not isinstance(task_ids, list) or len(task_ids) != 10:
        raise RuntimeError("frozen Task86 schedule schema/count mismatch")
    schedule_body = {k: v for k, v in task86_schedule.items() if k != "canonical_sha256"}
    if canonical_sha(schedule_body) != task86_schedule.get("canonical_sha256"):
        raise RuntimeError("Task86 schedule canonical hash mismatch")
    if task86_split.get("train_task_ids") != task_ids:
        raise RuntimeError("Task86 split task order differs from the frozen schedule")
    if len(source_rows) != 20:
        raise RuntimeError(f"Task86 train Parquet must have 20 rows, got {len(source_rows)}")

    sys.path.insert(0, str(TASK86_BUNDLE))
    preflight = import_file("task86_grpo_preflight_bv3", TASK86_BUNDLE / "task86_grpo_preflight.py")
    by_task: dict[str, list[tuple[int, dict[str, Any], dict[str, Any]]]] = defaultdict(list)
    for row_index, (row, entry) in enumerate(zip(source_rows, entries, strict=True)):
        extra = row.get("extra_info") or {}
        if extra.get("task_id") != entry.get("task_id"):
            raise RuntimeError(f"Task86 row {row_index} task ID does not match frozen schedule")
        digest = preflight._task86_input_sha256(row)
        if digest != entry.get("task_input_sha256"):
            raise RuntimeError(f"Task86 row {row_index} input hash does not match frozen schedule")
        if str(entry["task_id"]) not in task_ids:
            raise RuntimeError(f"unexpected training task {entry['task_id']}")
        by_task[str(entry["task_id"])].append((row_index, row, entry))
    if set(by_task) != set(task_ids) or any(len(by_task[task_id]) != 2 for task_id in task_ids):
        raise RuntimeError("each frozen task must have exactly two source rows")
    for task_id in task_ids:
        rows_for_task = by_task[task_id]
        if len({preflight._task86_input_sha256(row) for _, row, _ in rows_for_task}) != 1:
            raise RuntimeError(f"the two Task86 rows for {task_id} do not share one input identity")
        if len({entry.get("sif_sha256") for _, _, entry in rows_for_task}) != 1:
            raise RuntimeError(f"the two Task86 rows for {task_id} disagree on SIF identity")
        frozen_sif = Path(str(rows_for_task[0][2]["sif_path"]))
        if not frozen_sif.is_file() or frozen_sif.is_symlink():
            raise RuntimeError(f"frozen SIF is missing or indirect for {task_id}: {frozen_sif}")
        if sha256_file(frozen_sif) != rows_for_task[0][2]["sif_sha256"]:
            raise RuntimeError(f"frozen SIF SHA mismatch for {task_id}")

    return task86_schedule, source_rows, task_ids, (task86_table, by_task, preflight, b2_schedule, b2_plan)


def planned_groups(schedule: dict[str, Any]) -> list[list[str]]:
    entries = schedule["entries"]
    groups: list[list[str]] = []
    for global_update in range(1, UPDATES + 1):
        base_update = ((global_update - 1) % 5) + 1
        group = [str(e["task_id"]) for e in entries if int(e["update"]) == base_update]
        if len(group) != 4 or len(set(group)) != 4:
            raise RuntimeError(f"frozen Task86 base update {base_update} is not a four-distinct-task batch")
        groups.append(group)
    return groups


def rekey_row(row: dict[str, Any], global_update: int, expected_seed: int) -> tuple[dict[str, Any], list[str]]:
    new_row = copy.deepcopy(row)
    extra = copy.deepcopy(new_row.get("extra_info") or {})
    if "seed" in extra and int(extra["seed"]) != expected_seed:
        raise RuntimeError(f"unexpected inherited seed metadata: {extra['seed']}")
    removed = []
    for key in STALE_ROW_IDENTITY_FIELDS:
        if key in extra:
            removed.append(key)
            extra.pop(key)
    extra["schedule_update"] = int(global_update)
    new_row["extra_info"] = extra
    return new_row, removed


def paired_rollout_seed(seed: int, task_id: str, update: int, sample_index: int, turn_index: int) -> int:
    material = (
        f"formal-v23-monday-n36-rollout-v1|{int(seed)}|{task_id}|"
        f"{int(update)}|{int(sample_index)}|{int(turn_index)}"
    ).encode("utf-8")
    return int.from_bytes(hashlib.sha256(material).digest()[:8], "big") & 0x7FFFFFFF


def production_loader(parquet_path: Path, cache_root: Path):
    """Load exact Task83 PromptDataset + Mixin DataLoader with the real tokenizer."""
    os.environ["HF_DATASETS_CACHE"] = str(cache_root / "datasets")
    os.environ["HF_HOME"] = str(cache_root / "hf_home")
    os.environ["TRANSFORMERS_CACHE"] = str(cache_root / "transformers")
    for name in ("HF_DATASETS_CACHE", "HF_HOME", "TRANSFORMERS_CACHE"):
        Path(os.environ[name]).mkdir(parents=True, exist_ok=True)

    sys.path.insert(0, str(SKYRL_ROOT))
    sys.path.insert(0, str(MODE_AWARE.parent))
    from transformers import AutoTokenizer
    from formal_v22_stage0a_action_format import ModeAwareTokenizer
    from skyrl_train.dataset.dataset import PromptDataset
    from skyrl_train.trainer import RayPPOTrainer
    import torch

    if torch.cuda.is_initialized() or torch.cuda.device_count() != 0:
        raise RuntimeError("CPU-only gate failed: CUDA initialized or visible")
    base_tokenizer = AutoTokenizer.from_pretrained(
        str(M0_ROOT), trust_remote_code=True, use_fast=True, local_files_only=True
    )
    tokenizer = ModeAwareTokenizer(base_tokenizer, "current_thinking")
    dataset = PromptDataset(
        [str(parquet_path)],
        tokenizer,
        max_prompt_length=36608,
        num_workers=1,
    )
    if not hasattr(dataset, "collate_fn"):
        raise RuntimeError("real PromptDataset lacks collate_fn")

    task83_module = import_file("task83_turn_credit_pilot_train_bv3", TASK83_TRAINER)
    mixin = task83_module.TurnCreditTrainerMixin

    class TurnCreditTrainer(mixin, RayPPOTrainer):
        pass

    mro = TurnCreditTrainer.__mro__
    if mro[1] is not mixin or mro[2] is not RayPPOTrainer:
        raise RuntimeError("actual Task83 TurnCreditTrainer MRO changed")
    if TurnCreditTrainer.build_dataloader is not mixin.build_dataloader:
        raise RuntimeError("production MRO no longer resolves the Task83 Mixin loader")

    trainer = object.__new__(TurnCreditTrainer)
    trainer.cfg = SimpleNamespace(
        trainer=SimpleNamespace(train_batch_size=TRAIN_BATCH_SIZE, eval_batch_size=TRAIN_BATCH_SIZE, seed=BASE_SEED, epochs=1)
    )
    trainer.total_training_steps = None
    loader = TurnCreditTrainer.build_dataloader(trainer, dataset, is_train=True)
    batches = list(loader)
    if torch.cuda.is_initialized():
        raise RuntimeError("CPU-only gate failed: CUDA initialized during loader replay")
    return batches, dataset, TurnCreditTrainer, torch


def row_identity_from_collated(row: dict[str, Any]) -> tuple[str, int, dict[str, Any]]:
    env_extra = row["env_extras"]
    extra_info = env_extra.get("extra_info") or {}
    task_id = str(extra_info.get("task_id") or "")
    update = int(extra_info.get("schedule_update") or 0)
    return task_id, update, env_extra


def replay_production_batches(parquet_path: Path, cache_root: Path) -> tuple[list[list[tuple[str, int]]], Any, Any]:
    batches, dataset, trainer_class, torch = production_loader(parquet_path, cache_root)
    if len(dataset) != 80 or len(batches) != 20 or any(len(batch) != TRAIN_BATCH_SIZE for batch in batches):
        raise RuntimeError(f"production loader shape mismatch: dataset={len(dataset)} batches={len(batches)}")
    identities = []
    for batch in batches:
        identities.append([row_identity_from_collated(row)[:2] for row in batch])
    return identities, dataset, (trainer_class, torch)


def simulate_runtime_slots(
    batch_identities: list[list[tuple[str, int]]],
    rollouts_per_prompt: int = ROLLOUTS_PER_PROMPT,
) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
    """Mirror RayPPOTrainer._prepare_generator_input and Task83 generate()."""
    seen: dict[tuple[int, str, int], dict[str, int]] = {}
    slots: list[dict[str, Any]] = []
    duplicates: list[dict[str, Any]] = []
    for batch_no, batch in enumerate(batch_identities, start=1):
        sample_counts: dict[tuple[str, int], int] = {}
        for task_id, update in batch:
            if not task_id or update < 1:
                raise RuntimeError("missing task_id or nonpositive schedule_update in production batch")
            counter_key = (task_id, update)
            for _ in range(rollouts_per_prompt):
                sample_index = sample_counts.get(counter_key, 0)
                sample_counts[counter_key] = sample_index + 1
                key = (update, task_id, sample_index)
                record = {"batch": batch_no, "task_id": task_id, "schedule_update": update, "sample_index": sample_index}
                if key in seen:
                    duplicates.append({"key": list(key), "first_batch": seen[key]["batch"], "duplicate_batch": batch_no})
                else:
                    seen[key] = {"batch": batch_no}
                slots.append(record)
    return slots, duplicates


def build_candidate() -> tuple[dict[str, Any], Path, Path]:
    import pyarrow as pa
    import pyarrow.parquet as pq

    schedule, source_rows, task_ids, payload = frozen_inputs()
    source_table, by_task, preflight, b2_schedule, b2_plan = payload
    groups = planned_groups(schedule)
    b2_recorded_groups = [entry["task_ids_in_loader_order"] for entry in b2_schedule.get("updates_schedule", [])]
    if b2_recorded_groups != groups:
        raise RuntimeError("B2 frozen schedule does not match the repeated Task86 five-update groups")
    b2_sampler_contract = b2_schedule.get("sampler_contract") or {}
    if b2_sampler_contract.get("shuffle") is not True or int(b2_sampler_contract.get("num_workers", -1)) != 8:
        raise RuntimeError("B2 recorded sampler contract no longer matches the inspected base-loader assumptions")
    if Counter(task_id for group in groups for task_id in group) != Counter({task_id: 8 for task_id in task_ids}):
        raise RuntimeError("planned B-v3 groups do not contain each frozen task exactly eight times")
    if OUTPUT_ROOT.exists() or OUTPUT_ROOT.is_symlink():
        raise RuntimeError(f"new B-v3 schedule output already exists; refusing overwrite: {OUTPUT_ROOT}")
    if CPU_CACHE_ROOT.exists() or CPU_CACHE_ROOT.is_symlink():
        raise RuntimeError(f"new B-v3 CPU cache root already exists; refusing reuse: {CPU_CACHE_ROOT}")
    run_root = TASK88 / "runs/task88_m0_direct_grpo_u20_v3"
    status_root = TASK88 / "status/arm_b_v3"
    if run_root.exists() or status_root.exists():
        raise RuntimeError("B-v3 run/status root already exists; refusing to collide")

    OUTPUT_ROOT.mkdir(parents=True, exist_ok=False)
    CPU_CACHE_ROOT.mkdir(parents=True, exist_ok=False)
    rows_out: list[dict[str, Any]] = []
    source_cycle: Counter[str] = Counter()
    source_map: list[dict[str, Any]] = []
    stale_removed: Counter[str] = Counter()
    task_entry: dict[str, dict[str, Any]] = {}
    for entry in schedule["entries"]:
        task_entry.setdefault(str(entry["task_id"]), entry)

    for update, group in enumerate(groups, start=1):
        for prompt_slot, task_id in enumerate(group):
            candidates = by_task[task_id]
            choice = source_cycle[task_id] % len(candidates)
            source_index, source_row, source_entry = candidates[choice]
            source_cycle[task_id] += 1
            row, removed = rekey_row(source_row, update, BASE_SEED)
            stale_removed.update(removed)
            frozen_entry = task_entry[task_id]
            if preflight._task86_input_sha256(row) != frozen_entry["task_input_sha256"]:
                raise RuntimeError(f"B-v3 rekey changed frozen prompt/environment identity for {task_id}")
            if str(source_entry.get("sif_sha256")) != str(frozen_entry.get("sif_sha256")):
                raise RuntimeError(f"source SIF identity mismatch for {task_id}")
            rows_out.append(row)
            source_map.append({
                "logical_update": update,
                "prompt_slot": prompt_slot,
                "physical_row": (update - 1) * TRAIN_BATCH_SIZE + prompt_slot,
                "source_task86_row": source_index,
                "task_id": task_id,
                "task_input_sha256": frozen_entry["task_input_sha256"],
                "sif_path": frozen_entry["sif_path"],
                "sif_sha256": frozen_entry["sif_sha256"],
                "rollouts": ROLLOUTS_PER_PROMPT,
            })
    if any(source_cycle[task_id] != 8 for task_id in task_ids):
        raise RuntimeError("source-row reuse count differs from eight occurrences per task")
    if any(v != 4 for v in Counter((m["task_id"], m["source_task86_row"]) for m in source_map).values()):
        raise RuntimeError("each of the two identical Task86 source rows must be reused four times per task")

    table = pa.Table.from_pylist(rows_out, schema=source_table.schema)
    parquet_path = OUTPUT_ROOT / "arm_b_v3_train.parquet"
    temp_path = OUTPUT_ROOT / "arm_b_v3_train.parquet.tmp"
    manifest_path = OUTPUT_ROOT / "arm_b_v3_schedule.json"
    if parquet_path.exists() or temp_path.exists() or manifest_path.exists():
        raise RuntimeError("candidate output path is occupied; refusing overwrite")
    pq.write_table(table, temp_path, compression="zstd")
    with temp_path.open("rb") as stream:
        os.fsync(stream.fileno())
    os.replace(temp_path, parquet_path)
    dir_fd = os.open(OUTPUT_ROOT, os.O_RDONLY)
    try:
        os.fsync(dir_fd)
    finally:
        os.close(dir_fd)

    loaded = pq.read_table(parquet_path).to_pylist()
    if len(loaded) != 80:
        raise RuntimeError("B-v3 Parquet row count is not 80")
    for update in range(1, UPDATES + 1):
        batch_rows = loaded[(update - 1) * 4 : update * 4]
        group = groups[update - 1]
        observed_ids = [str((row.get("extra_info") or {}).get("task_id")) for row in batch_rows]
        observed_updates = [int((row.get("extra_info") or {}).get("schedule_update") or 0) for row in batch_rows]
        if observed_ids != group or observed_updates != [update] * 4:
            raise RuntimeError(f"B-v3 physical row batch {update} is not bound to its logical update")
        for row in batch_rows:
            extra = row.get("extra_info") or {}
            if any(extra.get(key) is not None for key in STALE_ROW_IDENTITY_FIELDS):
                raise RuntimeError(f"stale rollout identity metadata remains in update {update}")
            if extra.get("seed") is not None and int(extra["seed"]) != BASE_SEED:
                raise RuntimeError("base seed metadata changed")

    manifest: dict[str, Any] = {
        "schema": "task88-arm-b-v3-sequential-production-loader-schedule-v1",
        "status": "CPU_CANDIDATE_BUILT_PENDING_FULL_VERIFICATION",
        "arm": "B-v3",
        "model_source_tree_sha256": EXPECTED["m0_tree"],
        "base_seed": BASE_SEED,
        "logical_optimizer_updates": UPDATES,
        "prompts_per_update": TRAIN_BATCH_SIZE,
        "rollouts_per_prompt": ROLLOUTS_PER_PROMPT,
        "fresh_rollout_slots": UPDATES * TRAIN_BATCH_SIZE * ROLLOUTS_PER_PROMPT,
        "task_ids_in_task86_frozen_order": task_ids,
        "task_occurrences": {task_id: 8 for task_id in task_ids},
        "schedule_rule": "repeat the exact frozen Task86 five-update groups in order four times; each physical sequential batch is one logical optimizer update",
        "production_loader_contract": {
            "trainer_class": "TurnCreditTrainer(Task83 TurnCreditTrainerMixin, pinned RayPPOTrainer)",
            "loader_method_owner": "Task83 TurnCreditTrainerMixin.build_dataloader",
            "loader_class": "torchdata.stateful_dataloader.StatefulDataLoader",
            "shuffle": False,
            "num_workers": 0,
            "batch_size": TRAIN_BATCH_SIZE,
            "drop_last": True,
            "dataloader_seed": BASE_SEED,
            "dataset_class": "skyrl_train.dataset.dataset.PromptDataset",
            "dataset_filter_preserves_source_order": True,
            "tokenizer": "local M0 AutoTokenizer wrapped by ModeAwareTokenizer(current_thinking); tokenizer-only, no model weights loaded",
            "max_prompt_length": 36608,
            "real_qwen_tokenizer": True,
        },
        "trainer_input_expansion": {
            "function": "RayPPOTrainer._prepare_generator_input",
            "n_samples_per_prompt": ROLLOUTS_PER_PROMPT,
            "expansion_order": "row-major; each prompt's env_extra repeated four times",
            "sample_index_counter_scope": "one generate() call, keyed by (task_id, schedule_update)",
        },
        "row_rekeying": {
            "only_scientific_input_change": "none",
            "operational_field_changed": "extra_info.schedule_update set to global logical optimizer update 1..20",
            "stale_identity_fields_removed_if_present": list(STALE_ROW_IDENTITY_FIELDS),
            "inherited_seed_policy": "base seed remains 17; Task83 paired rollout seed is re-derived from new global schedule_update and sample/turn index, intentionally yielding fresh rollout randomness",
            "removed_field_counts": dict(stale_removed),
        },
        "source_hashes": {
            "B2_plan_file_sha256": EXPECTED["b2_plan_file"],
            "B2_plan_canonical_sha256": EXPECTED["b2_plan_canonical"],
            "B2_schedule_sha256": EXPECTED["b2_schedule"],
            "B2_parquet_sha256": EXPECTED["b2_parquet"],
            "Task86_schedule_sha256": EXPECTED["task86_schedule"],
            "Task86_train_parquet_sha256": EXPECTED["task86_parquet"],
            "Task86_split_sha256": EXPECTED["task86_split"],
            "Task83_trainer_sha256": EXPECTED["task83_trainer"],
            "SkyRL_trainer_sha256": EXPECTED["skyrl_trainer"],
            "SkyRL_PromptDataset_sha256": EXPECTED["skyrl_dataset"],
            "ModeAwareTokenizer_source_sha256": EXPECTED["mode_aware"],
            "builder_script_sha256": sha256_file(Path(__file__).resolve()),
            "candidate_parquet_sha256": sha256_file(parquet_path),
        },
        "task_input_sha256_by_id": {task_id: task_entry[task_id]["task_input_sha256"] for task_id in task_ids},
        "sif_sha256_by_id": {task_id: task_entry[task_id]["sif_sha256"] for task_id in task_ids},
        "b2_recorded_sampler_claim": {
            "shuffle": b2_sampler_contract.get("shuffle"),
            "num_workers": b2_sampler_contract.get("num_workers"),
            "batch_size": b2_sampler_contract.get("batch_size"),
            "production_task83_mixin_actual_shuffle": False,
            "production_task83_mixin_actual_num_workers": 0,
        },
        "source_row_map": source_map,
        "model_calls": 0,
        "generation_requests": 0,
        "rollouts": 0,
        "optimizer_updates": 0,
        "critic_calls": 0,
        "teacher_calls": 0,
        "endpoint_evaluations": 0,
        "claim_created": False,
        "run_root_created": False,
    }
    return manifest, parquet_path, manifest_path


def validate_manifest_groups(manifest: dict[str, Any], groups: list[list[str]]) -> None:
    if manifest.get("logical_optimizer_updates") != UPDATES:
        raise RuntimeError("manifest does not declare exactly 20 logical updates")
    if manifest.get("fresh_rollout_slots") != 320:
        raise RuntimeError("manifest does not declare exactly 320 rollout slots")
    if len(manifest.get("source_row_map", [])) != 80:
        raise RuntimeError("manifest source row map must cover 80 prompt rows")
    rows = manifest["source_row_map"]
    for update in range(1, UPDATES + 1):
        observed = [x["task_id"] for x in rows[(update - 1) * 4 : update * 4]]
        if observed != groups[update - 1]:
            raise RuntimeError(f"manifest task group mismatch at update {update}")


def finalize_and_verify(manifest: dict[str, Any], parquet_path: Path, manifest_path: Path) -> dict[str, Any]:
    schedule, _, task_ids, payload = frozen_inputs()
    _, _, preflight, _, _ = payload
    groups = planned_groups(schedule)
    validate_manifest_groups(manifest, groups)
    import pyarrow.parquet as pq

    raw_rows = pq.read_table(parquet_path).to_pylist()
    if len(raw_rows) != 80:
        raise RuntimeError("candidate Parquet row count changed")
    task_entry: dict[str, dict[str, Any]] = {}
    for entry in schedule["entries"]:
        task_entry.setdefault(str(entry["task_id"]), entry)
    for row in raw_rows:
        extra = row.get("extra_info") or {}
        task_id = str(extra.get("task_id") or "")
        if task_id not in task_entry:
            raise RuntimeError(f"candidate has an unexpected task ID {task_id}")
        if preflight._task86_input_sha256(row) != task_entry[task_id]["task_input_sha256"]:
            raise RuntimeError(f"candidate task/environment input hash changed for {task_id}")
        if int(extra.get("seed", BASE_SEED)) != BASE_SEED:
            raise RuntimeError("candidate base seed metadata is stale or changed")

    if sha256_file(parquet_path) != manifest["source_hashes"]["candidate_parquet_sha256"]:
        raise RuntimeError("candidate Parquet SHA no longer matches manifest")
    if sha256_file(Path(__file__).resolve()) != manifest["source_hashes"]["builder_script_sha256"]:
        raise RuntimeError("builder script SHA no longer matches manifest")

    batches, dataset, trainer_class, torch = production_loader(parquet_path, CPU_CACHE_ROOT)
    if len(dataset) != 80 or len(batches) != UPDATES:
        raise RuntimeError(f"production loader returned dataset={len(dataset)} batches={len(batches)}")
    actual_groups: list[list[str]] = []
    actual_updates: list[list[int]] = []
    loader_row_ids: list[list[str]] = []
    for update, batch in enumerate(batches, start=1):
        if len(batch) != 4:
            raise RuntimeError(f"production loader update {update} has {len(batch)} prompts")
        ids: list[str] = []
        steps: list[int] = []
        for row in batch:
            task_id, row_update, env_extra = row_identity_from_collated(row)
            ids.append(task_id)
            steps.append(row_update)
        if ids != groups[update - 1] or steps != [update] * 4:
            raise RuntimeError(f"actual production loader mismatch at update {update}: {ids}, {steps}")
        if len(set(ids)) != 4:
            raise RuntimeError(f"actual production update {update} does not contain four distinct tasks")
        actual_groups.append(ids)
        actual_updates.append(steps)
        loader_row_ids.append(ids)

    b2_batches, b2_dataset, b2_trainer_class, b2_torch = production_loader(B2_PARQUET, CPU_CACHE_ROOT)
    if len(b2_dataset) != 80 or len(b2_batches) != 20:
        raise RuntimeError("B2 negative fixture did not traverse the full production loader")
    b2_identities = []
    b2_groups = []
    for batch in b2_batches:
        if len(batch) != 4:
            raise RuntimeError("B2 production loader batch size changed")
        identity = [row_identity_from_collated(row)[:2] for row in batch]
        b2_identities.append(identity)
        b2_groups.append([task for task, _ in identity])
    b2_slots, b2_duplicates = simulate_runtime_slots(b2_identities)
    if not b2_duplicates:
        raise RuntimeError("B2 negative fixture unexpectedly passed runtime-key uniqueness")
    if not any(len(set(group)) != 4 for group in b2_groups):
        raise RuntimeError("B2 negative fixture did not expose duplicate task IDs in actual batches")
    expected_first = {
        "key": [4, "task_000000_4ad2b6d1", 0],
        "first_batch": 2,
        "duplicate_batch": 3,
    }
    if b2_duplicates[0] != expected_first:
        raise RuntimeError(f"B2 first collision differs from observed runtime evidence: {b2_duplicates[0]}")

    b3_identities = [[(str((row.get("extra_info") or {}).get("task_id")), int((row.get("extra_info") or {}).get("schedule_update") or 0)) for row in pq.read_table(parquet_path).to_pylist()[i:i+4]] for i in range(0, 80, 4)]
    b3_slots, b3_duplicates = simulate_runtime_slots(b3_identities)
    if len(b3_slots) != 320 or b3_duplicates:
        raise RuntimeError(f"B3 runtime key check failed: slots={len(b3_slots)}, duplicates={len(b3_duplicates)}")
    expected_keys = {(update, task_id, sample) for update, group in enumerate(groups, start=1) for task_id in group for sample in range(4)}
    actual_keys = {(s["schedule_update"], s["task_id"], s["sample_index"]) for s in b3_slots}
    if actual_keys != expected_keys or len(actual_keys) != 320:
        raise RuntimeError("B3 exact (update,task,sample) key set mismatch")
    run_root = TASK88 / "runs/task88_m0_direct_grpo_u20_v3"
    if run_root.exists():
        raise RuntimeError("B3 run root exists before authorization/preflight")
    runtime_paths = {
        str(run_root / "metrics/runtime" / f"update_{u:02d}" / task_id / f"sample_{sample+1:02d}")
        for u, task_id, sample in actual_keys
    }
    if len(runtime_paths) != 320:
        raise RuntimeError("B3 fully-qualified runtime path uniqueness failed")
    if any(Path(p).exists() for p in runtime_paths):
        raise RuntimeError("a B3 intended runtime path already exists")
    old_roots = [
        TASK88 / "runs/task88_m0_direct_grpo_u20_v2",
        TASK88 / "runs/task88_m3_grpo_sft_m2_u15_v1",
        TASK86 / "runs/grpo_sft_m2_seed17_raychildfix_20261018",
    ]
    overlap = [str(p) for p in runtime_paths if any(p.startswith(str(root.resolve()) + "/") for root in old_roots)]
    if overlap:
        raise RuntimeError(f"B3 runtime paths overlap an old Task86/Task88 run root: {overlap[0]}")

    seed_records = []
    seed_seen: dict[int, tuple[int, str, int, int]] = {}
    for update, group in enumerate(groups, start=1):
        for task_id in group:
            for sample_index in range(4):
                for turn_index in range(MAX_TURNS):
                    value = paired_rollout_seed(BASE_SEED, task_id, update, sample_index, turn_index)
                    key = (update, task_id, sample_index, turn_index)
                    if value in seed_seen:
                        raise RuntimeError(f"paired rollout seed collision: {key} collides with {seed_seen[value]}")
                    seed_seen[value] = key
                    seed_records.append({"logical_update": update, "task_id": task_id, "sample_index": sample_index, "turn_index": turn_index, "seed": value})
    if len(seed_records) != 2560:
        raise RuntimeError("B3 seed derivation did not cover 320 slots x 8 turns")

    current_file_hashes = {
        "task83_trainer": sha256_file(TASK83_TRAINER),
        "skyrl_trainer": sha256_file(SKYRL_TRAINER),
        "skyrl_dataset": sha256_file(SKYRL_DATASET),
        "mode_aware": sha256_file(MODE_AWARE),
    }
    if current_file_hashes != {k: EXPECTED[k] for k in current_file_hashes}:
        raise RuntimeError("source SHA changed during verification")
    tokenizer_files = {}
    for name in ("tokenizer.json", "tokenizer_config.json", "special_tokens_map.json", "config.json"):
        path = M0_ROOT / name
        if path.is_file():
            tokenizer_files[name] = sha256_file(path)

    manifest["status"] = "TASK88_B_V3_CPU_SCHEDULE_GATE_PASS"
    manifest["candidate_parquet_sha256"] = sha256_file(parquet_path)
    manifest["source_hashes"]["candidate_parquet_sha256"] = manifest["candidate_parquet_sha256"]
    manifest["tokenizer_files_sha256"] = tokenizer_files
    manifest["cpu_verification"] = {
        "production_mixin_mro": [cls.__module__ + "." + cls.__qualname__ for cls in trainer_class.__mro__[:5]],
        "b2_production_mixin_mro": [cls.__module__ + "." + cls.__qualname__ for cls in b2_trainer_class.__mro__[:5]],
        "production_loader_actual_groups_match_all_20": actual_groups == groups,
        "production_loader_actual_schedule_update_matches_1_to_20": actual_updates == [[i] * 4 for i in range(1, 21)],
        "production_dataset_rows": len(dataset),
        "production_dataloader_batches": len(batches),
        "production_loader_task_group_count": len(actual_groups),
        "b2_negative_fixture_rows": len(b2_dataset),
        "b2_negative_fixture_groups": b2_groups,
        "b2_negative_fixture_runtime_slot_count": len(b2_slots),
        "b2_negative_fixture_runtime_key_duplicate_count": len(b2_duplicates),
        "b2_first_runtime_key_collision": b2_duplicates[0],
        "b2_first_collision_path": str(TASK88 / "runs/task88_m0_direct_grpo_u20_v2/metrics/runtime/update_04/task_000000_4ad2b6d1/sample_01"),
        "b3_actual_production_runtime_slots": len(b3_slots),
        "b3_runtime_key_unique_count": len(actual_keys),
        "b3_runtime_key_duplicate_count": len(b3_duplicates),
        "b3_fully_qualified_runtime_paths_unique_count": len(runtime_paths),
        "b3_existing_runtime_paths": 0,
        "b3_base_update_ids": sorted({u for u, _, _ in actual_keys}),
        "b3_task_occurrences": dict(Counter(task for group in actual_groups for task in group)),
        "b3_rollout_seed_unique_count_for_8_turn_horizon": len(seed_seen),
        "stale_identity_fields_absent": True,
        "base_seed_unchanged": BASE_SEED,
        "real_tokenizer_loaded": True,
        "model_weights_loaded": False,
        "cuda_visible_devices": os.environ.get("CUDA_VISIBLE_DEVICES"),
        "cuda_initialized": bool(torch.cuda.is_initialized()),
        "cuda_device_count_visible": int(torch.cuda.device_count()),
        "ray_workers_started": False,
        "vllm_started": False,
        "model_calls": 0,
        "generation_requests": 0,
        "rollouts": 0,
        "optimizer_updates": 0,
        "critic_calls": 0,
        "teacher_calls": 0,
        "endpoint_evaluations": 0,
        "claim_created": False,
        "run_root_created": False,
    }
    if not all(
        manifest["cpu_verification"][field]
        for field in (
            "production_loader_actual_groups_match_all_20",
            "production_loader_actual_schedule_update_matches_1_to_20",
            "stale_identity_fields_absent",
            "real_tokenizer_loaded",
        )
    ):
        raise RuntimeError("B3 CPU schedule gate did not PASS")
    if manifest["cpu_verification"]["cuda_initialized"] or manifest["cpu_verification"]["cuda_device_count_visible"] != 0:
        raise RuntimeError("B3 CPU-only gate observed CUDA")
    if manifest["cpu_verification"]["model_calls"] or manifest["cpu_verification"]["optimizer_updates"]:
        raise RuntimeError("CPU-only gate counter is nonzero")

    raw = (json.dumps(manifest, sort_keys=True, indent=2, ensure_ascii=False) + "\n").encode("utf-8")
    fd = os.open(manifest_path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
    try:
        with os.fdopen(fd, "wb", closefd=False) as stream:
            stream.write(raw)
            stream.flush()
            os.fsync(fd)
    finally:
        os.close(fd)
    dir_fd = os.open(manifest_path.parent, os.O_RDONLY)
    try:
        os.fsync(dir_fd)
    finally:
        os.close(dir_fd)
    return manifest


def main() -> None:
    manifest, parquet_path, manifest_path = build_candidate()
    manifest = finalize_and_verify(manifest, parquet_path, manifest_path)
    print(json.dumps({
        "status": manifest["status"],
        "parquet_path": str(parquet_path),
        "parquet_sha256": manifest["candidate_parquet_sha256"],
        "manifest_path": str(manifest_path),
        "builder_sha256": manifest["source_hashes"]["builder_script_sha256"],
        "cpu_verification": manifest["cpu_verification"],
    }, sort_keys=True, indent=2, ensure_ascii=False))


if __name__ == "__main__":
    main()
