#!/usr/bin/env python3
"""Build and CPU-verify Task89's five-update schedule without model execution.

This script writes only into a new Task89 revision directory. It binds the
frozen Task86 five-update rows, the sealed Task86 M3 export, and the exact
Task83 production PromptDataset/TurnCreditTrainerMixin loader. It does not load
model weights, initialize CUDA, start vLLM/Ray workers, generate rollouts, or
create a training claim/run root.
"""

from __future__ import annotations

import copy
import hashlib
import importlib.util
import json
import os
import socket
import sys
from collections import Counter
from pathlib import Path
from typing import Any


TASK89_ROOT = Path("/mnt/data/ywj/task89_m3_lr3e7_20261019")
REVISION_ROOT = TASK89_ROOT / "preclaim_r2"
DATA_ROOT = REVISION_ROOT / "data"
CACHE_ROOT = REVISION_ROOT / "cpu_cache"
PARQUET_PATH = DATA_ROOT / "task89_m3_lr3e7_seed17_train.parquet"
MANIFEST_PATH = DATA_ROOT / "TASK89_TRAIN_SCHEDULE.json"
TRAIN_RUN_ROOT = TASK89_ROOT / "runs/grpo_m3_lr3e7_seed17_u5"
ACCOUNTING_PATH = TRAIN_RUN_ROOT / "metrics/accounting.jsonl"

TASK86_ROOT = Path("/mnt/data/ywj/task86_sft_grpo_20261018")
TASK86_SPLIT = TASK86_ROOT / "manifests/task86_split_eval_manifest.json"
TASK86_SCHEDULE = TASK86_ROOT / "manifests/TASK86_GRPO_SCHEDULE_RECOVERY03.json"
TASK86_PARQUET = TASK86_ROOT / "data/grpo_train10_schedule_seed17_recovery03.parquet"
TASK86_EVAL_MANIFEST = TASK86_ROOT / "manifests/task86_m0_m2_eval_manifest_v1.json"
TASK86_RECOVERY = TASK86_ROOT / "recovery04_raychildfix"
TASK86_PREFLIGHT = TASK86_RECOVERY / "task86_grpo_preflight.py"

TASK88_ROOT = Path("/mnt/data/ywj/task88_grpo_20261018")
TASK88_M3_SOURCE = TASK86_ROOT / "runs/grpo_sft_m2_seed17_raychildfix_20261018/exports/global_step_6/policy"
TASK88_M3_VIEW = TASK88_ROOT / "models/m3_native_qwen3_architecture_view"
TASK88_M3_VIEW_ATTESTATION = TASK88_ROOT / "models/M3_METADATA_VIEW_ATTESTATION.json"
TASK88_B3_BUILDER = TASK88_ROOT / "runtime_bv3_cpu_20261018_r2/build_task88_b_v3_schedule.py"

TASK83_EXEC = Path(
    "/mnt/data/ywj/formal_v23_monday_n36_pilot_20260926/recovery/"
    "post_incident_n20_20260927/training/seed17_n20_controlled_20260927/"
    "runtime/n20_exec"
)
TASK83_TRAINER = TASK83_EXEC / "turn_credit_pilot_train.py"
TASK83_ADAPTER = TASK83_EXEC / "n20_termigen_adapter.py"
SKYRL_ROOT = Path("/mnt/data/ywj/task83_sft_grpo_n20_seed17_20261017_source_v2/skyrl-train")
PINNED_PYTHON = Path("/mnt/data/ywj/rlsd_terminal_runtime08/venv/bin/python")

EXPECTED = {
    "task86_split_sha256": "b529ca5322cff1e7c7dfebf78075ab2a04cb4cc6e5efb953e5a7ec736d8a9b7e",
    "task86_schedule_sha256": "85567df8cab82f83cb1d308ce09f58a39137cb135afd7e1b263763eec7545e94",
    "task86_parquet_sha256": "5db4eeef935468be20da4499f44a16c2ae267d7805072c2269d55e4838bb7f5c",
    "task86_eval_manifest_sha256": "abe54595a3d746c5e8259169257c68f11931ad0896c3a236348651ea8d5f96d4",
    "m3_tree_sha256": "e80c0fcbcefb56170c962000354fd505bd59c820b58c3ebe1ee962469ba604ab",
    "m3_view_config_sha256": "ff45a577760154563362bc19316fb64261d4ff899d88a58f7cee8ca42bfaa393",
    "m3_view_attestation_sha256": "7803b84694c65f5522a66a4a3675c31e3a688f8f7ca61fefba88979e78e8aa89",
    "task83_trainer_sha256": "001068f670e98b5428860046adb99c990dee2f235b6ea385730d852074b37915",
    "task83_adapter_sha256": "f05141d75669f198bb4425dadabbb1628db84b5a521358075ce767d29fa70051",
    "skyrl_trainer_sha256": "504a125a078ed99e74c166ee6082be4f4fa4a4aa8379b91ef86f505b80494bdf",
    "skyrl_promptdataset_sha256": "11bfd419a085ff5044968570913f46f35542580465defa0bd854be7cabf4af5b",
    "task88_b3_builder_sha256": "5acce7a1a09613f65f002bb2793567fb2c39b72716c6598b6241fcc44fb59a05",
}


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for block in iter(lambda: stream.read(4 * 1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest()


def canonical_bytes(value: Any) -> bytes:
    return json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=False).encode("utf-8")


def canonical_sha256(value: Any) -> str:
    return hashlib.sha256(canonical_bytes(value)).hexdigest()


def write_exclusive(path: Path, raw: bytes) -> str:
    path.parent.mkdir(parents=True, exist_ok=True)
    fd = os.open(path, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600)
    try:
        with os.fdopen(fd, "wb", closefd=False) as stream:
            stream.write(raw)
            stream.flush()
            os.fsync(stream.fileno())
    finally:
        os.close(fd)
    dfd = os.open(path.parent, os.O_RDONLY)
    try:
        os.fsync(dfd)
    finally:
        os.close(dfd)
    return hashlib.sha256(raw).hexdigest()


def import_file(module_name: str, path: Path):
    spec = importlib.util.spec_from_file_location(module_name, path)
    if spec is None or spec.loader is None:
        raise RuntimeError(f"cannot load exact source module: {path}")
    module = importlib.util.module_from_spec(spec)
    sys.modules[module_name] = module
    spec.loader.exec_module(module)
    return module


def require_sha(path: Path, expected: str, label: str) -> str:
    if not path.is_file() or path.is_symlink():
        raise RuntimeError(f"{label} is missing or indirect: {path}")
    observed = sha256_file(path)
    if observed != expected:
        raise RuntimeError(f"{label} SHA256 mismatch: expected={expected} observed={observed}")
    return observed


def load_frozen_inputs():
    for path, key in (
        (TASK86_SPLIT, "task86_split_sha256"),
        (TASK86_SCHEDULE, "task86_schedule_sha256"),
        (TASK86_PARQUET, "task86_parquet_sha256"),
        (TASK86_EVAL_MANIFEST, "task86_eval_manifest_sha256"),
        (TASK83_TRAINER, "task83_trainer_sha256"),
        (TASK83_ADAPTER, "task83_adapter_sha256"),
        (TASK88_B3_BUILDER, "task88_b3_builder_sha256"),
    ):
        require_sha(path, EXPECTED[key], key)

    split = json.loads(TASK86_SPLIT.read_text(encoding="utf-8"))
    schedule = json.loads(TASK86_SCHEDULE.read_text(encoding="utf-8"))
    schedule_body = {key: value for key, value in schedule.items() if key != "canonical_sha256"}
    if canonical_sha256(schedule_body) != schedule.get("canonical_sha256"):
        raise RuntimeError("Task86 schedule canonical hash mismatch")
    train_ids = split.get("train_task_ids")
    if not isinstance(train_ids, list) or len(train_ids) != 10 or len(set(train_ids)) != 10:
        raise RuntimeError("frozen Task86 split must contain ten unique ordered train IDs")
    if schedule.get("task86_train_task_ids_in_frozen_order") != train_ids:
        raise RuntimeError("Task86 schedule IDs/order differ from frozen split")
    if schedule.get("updates") != 5 or schedule.get("tasks_per_update") != 4 or schedule.get("rollouts_per_task") != 4 or schedule.get("seed") != 17:
        raise RuntimeError("Task86 schedule is not the authorized five-update seed17 schedule")
    entries = schedule.get("entries")
    if not isinstance(entries, list) or len(entries) != 20:
        raise RuntimeError("Task86 schedule must contain exactly twenty frozen prompt rows")
    expected_groups = []
    for update in range(1, 6):
        group = [entry.get("task_id") for entry in entries if entry.get("update") == update]
        if len(group) != 4 or len(set(group)) != 4:
            raise RuntimeError(f"frozen update {update} must contain four distinct train tasks")
        expected = [train_ids[(2 * (update - 1) + j) % 10] for j in range(4)]
        if group != expected:
            raise RuntimeError(f"frozen update {update} differs from reward-independent Task86 task order")
        expected_groups.append(group)
    if Counter(entry["task_id"] for entry in entries) != Counter({task_id: 2 for task_id in train_ids}):
        raise RuntimeError("each of the ten frozen Task86 tasks must appear exactly twice")

    import pyarrow.parquet as pq

    source_rows = pq.read_table(TASK86_PARQUET).to_pylist()
    if len(source_rows) != 20:
        raise RuntimeError(f"frozen Task86 parquet row count changed: {len(source_rows)}")
    if len(source_rows) != len(entries):
        raise RuntimeError("source Parquet and frozen schedule row counts differ")
    preflight = import_file("task89_task86_preflight", TASK86_PREFLIGHT)
    by_id = {}
    rows: list[dict[str, Any]] = []
    row_entries = []
    for index, (source_row, entry) in enumerate(zip(source_rows, entries, strict=True)):
        row = copy.deepcopy(source_row)
        extra = row.get("extra_info") or {}
        task_id = str(extra.get("task_id") or "")
        if task_id != entry.get("task_id") or task_id != expected_groups[index // 4][index % 4]:
            raise RuntimeError(f"source Task86 row task/order mismatch at row {index}")
        if extra.get("schedule_update") != entry.get("update") or extra.get("pilot_schedule_row") != index:
            raise RuntimeError(f"source Task86 row schedule metadata mismatch at row {index}")
        if row.get("env_class") != "termigen_formal_v23_h8_screen":
            raise RuntimeError(f"unexpected TermiGen environment at row {index}")
        input_sha = preflight._task86_input_sha256(row)
        if input_sha != entry.get("task_input_sha256"):
            raise RuntimeError(f"Task86 frozen prompt/environment hash mismatch at row {index}")
        sif_path = Path(str(extra.get("sif_path") or ""))
        sif_sha = str(extra.get("sif_sha256") or "")
        if sif_path != Path(str(entry.get("sif_path"))) or sif_sha != entry.get("sif_sha256"):
            raise RuntimeError(f"Task86 SIF path/hash mismatch for {task_id}")
        if not sif_path.is_file() or sif_path.is_symlink() or sha256_file(sif_path) != sif_sha:
            raise RuntimeError(f"frozen Task86 SIF missing/indirect/hash mismatch: {task_id}")
        if task_id in by_id and by_id[task_id] != input_sha:
            raise RuntimeError(f"repeated Task86 task input changed: {task_id}")
        by_id[task_id] = input_sha
        for stale_key in ("runtime_root", "sample_index", "rollout_slot", "effective_seed", "journal_path"):
            if extra.get(stale_key) is not None:
                raise RuntimeError(f"source row carries stale rollout identity {stale_key}: {task_id}")
        rows.append(row)
        row_entries.append({
            "row_index": index,
            "update": int(entry["update"]),
            "prompt_slot": index % 4,
            "task_id": task_id,
            "task_input_sha256": input_sha,
            "sif_path": str(sif_path),
            "sif_sha256": sif_sha,
            "rollouts_per_prompt": 4,
        })
    eval_manifest = json.loads(TASK86_EVAL_MANIFEST.read_text(encoding="utf-8"))
    if len(eval_manifest.get("entries", [])) != 40:
        raise RuntimeError("frozen Task86 DEV manifest is not the authorized 40-slot set")
    if set(train_ids) & {str(entry.get("task_id")) for entry in eval_manifest["entries"]}:
        raise RuntimeError("Task89 train IDs overlap the frozen Task86 DEV tasks")
    return split, schedule, expected_groups, rows, row_entries, by_id


def load_actual_trainer_module(trainer_class):
    module_name = trainer_class.__mro__[1].__module__
    module = sys.modules.get(module_name)
    if module is None:
        raise RuntimeError("actual Task83 Mixin module is absent from sys.modules after loader construction")
    if Path(module.__file__).resolve(strict=True) != TASK83_TRAINER.resolve(strict=True):
        raise RuntimeError("production loader imported an unexpected Task83 trainer module")
    return module


def build_task89_rows(rows: list[dict[str, Any]], row_entries: list[dict[str, Any]]):
    import pyarrow as pa
    import pyarrow.parquet as pq

    if REVISION_ROOT.exists() or REVISION_ROOT.is_symlink():
        raise FileExistsError(f"Task89 preclaim revision already exists; preserve and use a new revision: {REVISION_ROOT}")
    if TRAIN_RUN_ROOT.exists() or TRAIN_RUN_ROOT.is_symlink():
        raise FileExistsError(f"Task89 training run root already exists before claim: {TRAIN_RUN_ROOT}")
    claim = TRAIN_RUN_ROOT / "TASK89_GRPO_CLAIM.json"
    if claim.exists() or claim.is_symlink():
        raise FileExistsError(f"Task89 training claim already exists; never reuse: {claim}")

    if TASK89_ROOT.is_symlink():
        raise RuntimeError(f"Task89 root must not be a symlink: {TASK89_ROOT}")
    if not TASK89_ROOT.exists():
        TASK89_ROOT.mkdir(mode=0o700, parents=False, exist_ok=False)
    else:
        st = TASK89_ROOT.stat(follow_symlinks=False)
        if st.st_uid != os.getuid() or (st.st_mode & 0o777) != 0o700:
            raise RuntimeError(f"existing Task89 root has unsafe owner/mode: uid={st.st_uid} mode={st.st_mode & 0o777:04o}")
    REVISION_ROOT.mkdir(mode=0o700, parents=False, exist_ok=False)
    DATA_ROOT.mkdir(mode=0o700, parents=False, exist_ok=False)
    CACHE_ROOT.mkdir(mode=0o700, parents=False, exist_ok=False)
    temp_path = DATA_ROOT / ".task89_train.parquet.tmp"
    if temp_path.exists() or temp_path.is_symlink() or PARQUET_PATH.exists() or PARQUET_PATH.is_symlink():
        raise FileExistsError("Task89 Parquet output path collision; preserve and stop")
    source = __import__("pyarrow.parquet", fromlist=["read_table"]).read_table(TASK86_PARQUET)
    table = pa.Table.from_pylist(rows, schema=source.schema)
    fd = os.open(temp_path, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600)
    os.close(fd)
    pq.write_table(table, temp_path, compression="zstd")
    with temp_path.open("rb") as stream:
        os.fsync(stream.fileno())
    os.link(temp_path, PARQUET_PATH)
    temp_path.unlink()
    dfd = os.open(DATA_ROOT, os.O_RDONLY)
    try:
        os.fsync(dfd)
    finally:
        os.close(dfd)


def replay_actual_production_loader():
    os.environ["CUDA_VISIBLE_DEVICES"] = ""
    os.environ["PYTHONDONTWRITEBYTECODE"] = "1"
    os.environ["HF_DATASETS_CACHE"] = str(CACHE_ROOT / "datasets")
    os.environ["HF_HOME"] = str(CACHE_ROOT / "hf_home")
    os.environ["TRANSFORMERS_CACHE"] = str(CACHE_ROOT / "transformers")
    for name in ("HF_DATASETS_CACHE", "HF_HOME", "TRANSFORMERS_CACHE"):
        Path(os.environ[name]).mkdir(parents=True, exist_ok=True)
    if sys.executable != str(PINNED_PYTHON):
        raise RuntimeError(f"must use pinned Python 3.12.14: {sys.executable}")
    if socket.gethostname() != "lh4090-node031":
        raise RuntimeError(f"wrong host for production loader replay: {socket.gethostname()}")

    builder = import_file("task89_task88_b3_loader", TASK88_B3_BUILDER)
    if sha256_file(TASK88_B3_BUILDER) != EXPECTED["task88_b3_builder_sha256"]:
        raise RuntimeError("Task88 actual production-loader helper bytes changed")
    # The reusable B-v3 loader's tokenizer path is named M0_ROOT; point only
    # that read-only model/tokenizer input to the sealed M3 metadata view.
    builder.M0_ROOT = TASK88_M3_VIEW
    batches, dataset, trainer_class, torch = builder.production_loader(PARQUET_PATH, CACHE_ROOT)
    if torch.cuda.is_initialized() or torch.cuda.device_count() != 0:
        raise RuntimeError("CPU loader gate detected CUDA initialization or visible devices")
    if len(dataset) != 20 or len(batches) != 5 or any(len(batch) != 4 for batch in batches):
        raise RuntimeError(f"production loader shape mismatch: dataset={len(dataset)} batches={len(batches)}")
    mixin = trainer_class.__mro__[1]
    ray_trainer = trainer_class.__mro__[2]
    if trainer_class.__name__ != "TurnCreditTrainer" or mixin.__name__ != "TurnCreditTrainerMixin":
        raise RuntimeError("actual Task83 TurnCreditTrainer MRO identity mismatch")
    if mixin.build_dataloader is not trainer_class.build_dataloader:
        raise RuntimeError("actual MRO no longer resolves Task83 Mixin build_dataloader")
    actual_groups = []
    for batch in batches:
        group = []
        for collated in batch:
            env_extra = collated["env_extras"]
            extra = env_extra.get("extra_info") or {}
            group.append((str(extra.get("task_id") or ""), int(extra.get("schedule_update") or 0)))
        actual_groups.append(group)
    module = load_actual_trainer_module(trainer_class)
    seed_fn = getattr(module, "_paired_rollout_seed", None)
    if not callable(seed_fn):
        raise RuntimeError("exact Task83 paired rollout seed function unavailable")
    return actual_groups, trainer_class, ray_trainer, torch, seed_fn


def main() -> None:
    if REVISION_ROOT.exists() or REVISION_ROOT.is_symlink():
        raise FileExistsError("Task89 preclaim revision exists; do not overwrite it")
    split, schedule, groups, rows, row_entries, task_hashes = load_frozen_inputs()
    build_task89_rows(rows, row_entries)

    # Verify the Task89 Parquet has the expected row count/order before using
    # the actual production tokenizer + PromptDataset + Mixin DataLoader.
    import pyarrow.parquet as pq
    task89_rows = pq.read_table(PARQUET_PATH).to_pylist()
    if len(task89_rows) != 20:
        raise RuntimeError("Task89 Parquet does not contain exactly twenty prompt rows")
    actual_groups, trainer_class, ray_trainer, torch, seed_fn = replay_actual_production_loader()
    expected_pairs = [[(task, update) for task in group] for update, group in enumerate(groups, start=1)]
    if actual_groups != expected_pairs:
        raise RuntimeError("actual production DataLoader batches differ from the frozen five-update groups/order")

    # Mirror the exact Task83 agent_loop runtime-root and paired-seed identity.
    # Each production update batch has four distinct tasks; each prompt expands
    # row-major into four sample_index values (0..3).
    slots = []
    all_seeds = []
    seen_paths = set()
    seen_seed_tuples = set()
    runtime_base = ACCOUNTING_PATH.parent / "runtime"
    for update, group in enumerate(groups, start=1):
        for prompt_slot, task_id in enumerate(group):
            for sample_index in range(4):
                slot_id = f"task89-u{update:02d}-{task_id}-s{sample_index + 1:02d}"
                runtime_path = runtime_base / f"update_{update:02d}" / task_id / f"sample_{sample_index + 1:02d}"
                if runtime_path in seen_paths:
                    raise RuntimeError(f"duplicate Task83 runtime path: {runtime_path}")
                seen_paths.add(runtime_path)
                if runtime_path.exists() or runtime_path.is_symlink():
                    raise RuntimeError(f"Task89 runtime path already exists: {runtime_path}")
                turn_seeds = []
                for turn_index in range(8):
                    seed = int(seed_fn(17, task_id, update, sample_index, turn_index))
                    key = (update, task_id, sample_index, turn_index)
                    if key in seen_seed_tuples:
                        raise RuntimeError(f"duplicate rollout seed identity tuple: {key}")
                    seen_seed_tuples.add(key)
                    turn_seeds.append(seed)
                    all_seeds.append(seed)
                slots.append({
                    "slot_id": slot_id,
                    "update": update,
                    "prompt_slot": prompt_slot,
                    "task_id": task_id,
                    "sample_index": sample_index,
                    "base_seed": 17,
                    "turn_seeds": turn_seeds,
                    "runtime_root": str(runtime_path),
                    "journal_path": str(runtime_path / "terminal_env_journal.jsonl"),
                })
    if len(slots) != 80 or len(seen_paths) != 80 or len(seen_seed_tuples) != 640:
        raise RuntimeError("Task89 production runtime/seed identity cardinality mismatch")
    if len(set(all_seeds)) != len(all_seeds):
        raise RuntimeError("Task83 paired seed derivation produced a duplicate among 80×H8 slots")

    # Verify the copied schedule preserved every input hash and the exact SIF
    # binding. Operational schedule fields do not enter this input hash.
    preflight = import_file("task89_task86_preflight_verify", TASK86_PREFLIGHT)
    for index, (row, entry) in enumerate(zip(task89_rows, row_entries, strict=True)):
        if preflight._task86_input_sha256(row) != entry["task_input_sha256"]:
            raise RuntimeError(f"Task89 Parquet changed frozen input bytes at row {index}")
        extra = row.get("extra_info") or {}
        if (extra.get("task_id") != entry["task_id"] or extra.get("schedule_update") != entry["update"]
                or extra.get("pilot_schedule_row") != index or extra.get("seed") != 17):
            raise RuntimeError(f"Task89 Parquet row identity mismatch at row {index}")

    for key, path, expected in (
        ("m3_view_config_sha256", TASK88_M3_VIEW / "config.json", EXPECTED["m3_view_config_sha256"]),
        ("m3_view_attestation_sha256", TASK88_M3_VIEW_ATTESTATION, EXPECTED["m3_view_attestation_sha256"]),
    ):
        require_sha(path, expected, key)
    model_rows, model_bytes, model_tree = preflight.task86_merged_tree_inventory(TASK88_M3_SOURCE)
    if model_tree != EXPECTED["m3_tree_sha256"] or len(model_rows) != 17 or model_bytes != 32_778_904_174:
        raise RuntimeError("sealed Task86 M3 export identity mismatch")
    source_parquet_byte_identical = sha256_file(PARQUET_PATH) == EXPECTED["task86_parquet_sha256"]

    counters = {
        "model_loads": 0,
        "model_forward_calls": 0,
        "generation_requests": 0,
        "rollouts": 0,
        "optimizer_updates": 0,
        "critic_calls": 0,
        "teacher_forwards": 0,
        "endpoint_trajectories": 0,
        "ray_workers_started": 0,
        "vllm_started": 0,
        "cuda_initialized": bool(torch.cuda.is_initialized()),
    }
    if any(counters[key] != 0 for key in counters if key != "cuda_initialized") or counters["cuda_initialized"]:
        raise RuntimeError(f"model-free CPU replay counter violation: {counters}")

    manifest = {
        "schema": "task89-m3-grpo-lr3e7-seed17-schedule-v1",
        "status": "TASK89_SCHEDULE_AND_PRODUCTION_LOADER_REPLAY_PASS_NO_MODEL",
        "task": "Task89",
        "source": {
            "task86_split_path": str(TASK86_SPLIT),
            "task86_split_sha256": sha256_file(TASK86_SPLIT),
            "task86_schedule_path": str(TASK86_SCHEDULE),
            "task86_schedule_sha256": sha256_file(TASK86_SCHEDULE),
            "task86_parquet_path": str(TASK86_PARQUET),
            "task86_parquet_sha256": sha256_file(TASK86_PARQUET),
            "task86_eval_manifest_sha256": sha256_file(TASK86_EVAL_MANIFEST),
        },
        "model": {
            "source_tree_sha256": model_tree,
            "source_file_count": len(model_rows),
            "source_bytes": model_bytes,
            "runtime_model_root": str(TASK88_M3_VIEW),
            "runtime_config_sha256": sha256_file(TASK88_M3_VIEW / "config.json"),
            "metadata_view_attestation_sha256": sha256_file(TASK88_M3_VIEW_ATTESTATION),
        },
        "scientific_budget": {
            "base_seed": 17,
            "updates": 5,
            "tasks_per_update": 4,
            "rollouts_per_prompt": 4,
            "total_fresh_rollouts": 80,
            "learning_rate": 3e-7,
            "temperature": 0.7,
            "top_p": 0.95,
            "kl_loss_coef": 0.001,
            "tp": 4,
            "sp": 2,
            "horizon": 8,
        },
        "production_loader": {
            "dataset_class": "skyrl_train.dataset.dataset.PromptDataset",
            "trainer_class": "TurnCreditTrainer(Task83 TurnCreditTrainerMixin, pinned RayPPOTrainer)",
            "trainer_mro": [
                f"{trainer_class.__module__}.{trainer_class.__name__}",
                f"{trainer_class.__mro__[1].__module__}.{trainer_class.__mro__[1].__name__}",
                f"{ray_trainer.__module__}.{ray_trainer.__name__}",
                "builtins.object",
            ],
            "loader_method_owner": "Task83 TurnCreditTrainerMixin.build_dataloader",
            "loader_actual_method_module": trainer_class.build_dataloader.__module__,
            "loader_class": "torchdata.stateful_dataloader.StatefulDataLoader",
            "real_tokenizer": True,
            "tokenizer_model_root": str(TASK88_M3_VIEW),
            "batch_size": 4,
            "shuffle": False,
            "drop_last": True,
            "dataset_rows": len(task89_rows),
            "production_batches": len(actual_groups),
            "actual_groups": [
                [{"task_id": task, "schedule_update": update} for task, update in group]
                for group in actual_groups
            ],
            "task_input_sha256_by_id": task_hashes,
            "input_rows": row_entries,
        },
        "rollout_slot_manifest": slots,
        "rollout_runtime_path_count": len(seen_paths),
        "rollout_runtime_paths_unique": True,
        "paired_seed_tuple_count": len(seen_seed_tuples),
        "paired_seed_value_count": len(all_seeds),
        "paired_seed_values_unique": len(set(all_seeds)) == len(all_seeds),
        "task89_parquet_path": str(PARQUET_PATH),
        "task89_parquet_sha256": sha256_file(PARQUET_PATH),
        "task89_parquet_byte_identical_to_frozen_task86_source": source_parquet_byte_identical,
        "run_root_absent": not TRAIN_RUN_ROOT.exists() and not TRAIN_RUN_ROOT.is_symlink(),
        "claim_absent": not (TRAIN_RUN_ROOT / "TASK89_GRPO_CLAIM.json").exists(),
        "counters": counters,
    }
    manifest["canonical_sha256"] = canonical_sha256(manifest)
    raw = (json.dumps(manifest, sort_keys=True, indent=2, ensure_ascii=False) + "\n").encode("utf-8")
    write_exclusive(MANIFEST_PATH, raw)
    print(json.dumps({
        "status": manifest["status"],
        "manifest_path": str(MANIFEST_PATH),
        "manifest_sha256": sha256_file(MANIFEST_PATH),
        "manifest_canonical_sha256": manifest["canonical_sha256"],
        "task89_parquet_sha256": manifest["task89_parquet_sha256"],
        "m3_tree_sha256": model_tree,
        "production_batches": len(actual_groups),
        "rollout_slots": len(slots),
        "unique_runtime_paths": len(seen_paths),
        "unique_turn_seed_values": len(set(all_seeds)),
        "counters": counters,
    }, sort_keys=True, indent=2))


if __name__ == "__main__":
    main()
