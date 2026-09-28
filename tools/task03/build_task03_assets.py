#!/usr/bin/env python3
"""Build/verify the isolated, model-free TASK03 preparation package.

The builder is intended to run on lh4090-node031 under the frozen Python 3.12
environment. It does not import torch/vLLM/Ray, instantiate a model, make a
generation request, train, evaluate, or modify any historical root. Build mode
refuses a pre-existing TASK03 root and creates every file exclusively.
"""

from __future__ import annotations

import argparse
import copy
import hashlib
import importlib.metadata
import json
import os
import platform
import shutil
import subprocess
from pathlib import Path
from typing import Any


REPOSITORY = "Back2p/RLSD-Terminal"
PROTOCOL_BASE_MAIN_SHA = "f7ba7c776b8e65b67ee8fce7fc7fc33eb00bb3a9"
TASK02_MANIFEST_SHA256 = "a2429656217836b6021248e2a64949bc8b01900c763ea68886e30aa3921b7de5"
TASK02_PARQUET_SHA256 = "4add858f42f15a7c03ee36b4afafdf19b5c1a441b8705bbfc4dd96f060920446"
TASK02_CONFIG_SHA256 = "3a7d9ab4d0365b096b9b40dd075c913cf37c8ab18683328f342e1d580e59d1df"
TASK02_TRAIN_SCRIPT_SHA256 = "001068f670e98b5428860046adb99c990dee2f235b6ea385730d852074b37915"
TASK02_ADAPTER_SHA256 = "f05141d75669f198bb4425dadabbb1628db84b5a521358075ce767d29fa70051"
N20_MANIFEST_SHA256 = "6ee7adfd02f1a1342d1ce14cab406a3dae7491e2ac861c5123b5df1addf19fea"
N20_CANONICAL_SHA256 = "0124b2a6b58fd874c5e053bd7f45daee86ce999145f4e2ce51904a2c1ae9e53f"
N20_TRAIN_PARQUET_SHA256 = "bc060010aeefc86fb64609bcfaf927e63bffa7558fb3ce7dd6f6c5fb908161ff"
EVAL_MANIFEST_SHA256 = "c533f7fc3df832e96ae40bad1c5e66f7ba5d9c2216cfc4c0edd3d5d1dc0a1864"
MODEL_PATH = Path("/mnt/data/ywj/seta_reproduction_20260826/models/Qwen3-8B")
BASE = Path("/mnt/data/ywj/formal_v23_monday_n36_pilot_20260926")
RECOVERY = BASE / "recovery/post_incident_n20_20260927"
N20_ROOT = RECOVERY / "training/seed17_n20_controlled_20260927"
N20_MANIFEST_PATH = RECOVERY / "n20_common_survivor_manifest.json"
N20_PARQUET_PATH = N20_ROOT / "data/train20_seed17.parquet"
N20_SOURCE_PROVENANCE = N20_ROOT / "manifests/train20_seed17_source_only.provenance.jsonl"
EVAL_MANIFEST_PATH = N20_ROOT / "manifests/n20_report_eval_manifest.json"
N20_EVALUATOR_PATH = N20_ROOT / "runtime/n20_exec/n20_report_eval.py"
TASK02_ROOT = Path("/mnt/data/ywj/formal_v23_weekly_task02_profile_20260928")
TASK02_MANIFEST_PATH = TASK02_ROOT / "manifests/task02_profile_manifest.json"
TASK02_CONFIG_PATH = TASK02_ROOT / "configs/grpo_task02_resolved.json"
TASK02_TRAIN_SCRIPT_PATH = TASK02_ROOT / "runtime/turn_credit_pilot_train.py"
TASK02_ADAPTER_PATH = TASK02_ROOT / "runtime/n20_termigen_adapter.py"
TASK02_SEED_MAP_PATH = TASK02_ROOT / "manifests/profile_rollout_seeds.json"
N20_OVERLAY_TRAIN_SCRIPT_PATH = RECOVERY / "runtime_overlay_main9bf2198/scripts/turn_credit_pilot_train.py"
TERMINAL_OVERLAY_ROOT = N20_ROOT / "runtime/n20_exec/terminal_rlsd_diag_overlay_20260928_v1/terminal_rlsd"
ACTION_FORMAT_PATH = Path("/mnt/data/ywj/formal_v23_monday_n36_pilot_20260926/execution_20260926_982f06d/repo/scripts/formal_v22_stage0a_action_format.py")
PYTHON = Path("/mnt/data/ywj/rlsd_terminal_runtime08/venv/bin/python")
# Prior model-free builds are preserved: attempt 01 stopped on the config-diff
# guard after writing its parquet; build02 gained interpreter bytecode during
# preflight; build03 exposed a reverse-record inventory contract mismatch. Use
# a fourth unique root; never resume or overwrite any earlier attempt.
TASK03_ROOT = Path("/mnt/data/ywj/formal_v23_weekly_task03_grpo_length_20260928_build04")
TASK03_RUN = TASK03_ROOT / "runs/task03_grpo_seed17_fullft_20updates"
TASK03_TOOL_PATHS = {
    "builder": "tools/task03/build_task03_assets.py",
    "optimizer_contract": "tools/task03/task03_optimizer_contract.py",
    "runtime_preflight": "tools/task03/task03_runtime_preflight.py",
    "unit_tests": "tools/task03/test_task03_optimizer_contract.py",
    "premodel_seal": "tools/task03/seal_task03_premodel.py",
}
ROLL_OUT_NAMESPACES = tuple(range(20001, 20021))
MILESTONE_STEPS = (5, 10, 20)
DISK_GUARD_BYTES = 1_100_000_000_000
# Protocol 159's conservative TASK03+TASK04 residual-asset estimate already
# includes the 25% contingency. Keep the hard free-space guard after that plan,
# not merely before allocation.
TASK03_TASK04_PROJECTED_BYTES = 819_300_000_000
N20_OVERLAY_TRAIN_SCRIPT_SHA256 = "7dab2f6ccd438d60f4b2e01f22bd6286c322f877e6f29f4b2f700ecdb8b11ad5"
ROLLOUT_SEED_FORMULA = (
    "formal-v23-monday-n36-rollout-v1|seed|task_id|schedule_update|sample_index|turn_index; "
    "SHA256 first 8 bytes big-endian masked to 31 bits"
)
EXPECTED_CONFIG_DIFFS = {
    "data.train_data",
    "trainer.ckpt_path",
    "trainer.export_path",
    "trainer.project_name",
    "trainer.run_name",
    "trainer.ckpt_interval",
    "trainer.max_ckpts_to_keep",
    "trainer.turn_credit.accounting_path",
    "trainer.turn_credit.provenance_path",
    "trainer.turn_credit.save_final_export",
    "trainer.turn_credit.optimizer_event_path",
    "trainer.turn_credit.checkpoint_steps",
    "trainer.terminal_rlsd.evidence_dir",
}

N20_EVALUATOR_SHA256 = "233b515cc6973c236774a6f3b0896645c5dd03e2d2e5f957518b320398d1ecb1"
ACTION_FORMAT_SHA256 = "66eee97ccc3977e2d5b370bd2dd2ba6d4e599ffcfd4b1a64afa288a4a44da3c3"
TERMINAL_OVERLAY_SHAS = {
    "__init__.py": "dc1560b0db82a829b144dbf99690f28ea5bb3487b3e079ad5b0079f0a919bf4c",
    "advantages.py": "0650a1d186e4c6f13d5358f6fecda9ecdf833e38bd3cbdf98a2f252fdcb11d4f",
    "alignment.py": "54dedae255be6881b4eb46994c8643887a6074903c159c5120981ef77d14f6ad",
    "hierarchical_credit.py": "948ebfd3c24de85ab930f4681801eb770869d7779a9d5c277a8d2985da226cd7",
    "hindsight_credit.py": "4d24ee1d8f0bca134bfdfed77edf99825f9924a9d1dd0bd670755521bcce78e1",
    "provenance.py": "a32178d60bf3584aa37370b9548102fba68b2268cba04e45d1e14a6c53017f9b",
    "termigen_env.py": "88ab88f728084a34fab977a62cd6ca6c91a1de0e3c6856fb25910a3db290590a",
    "termigen_skyrl_env.py": "416ff8d7d1c72aeac8a856c4024c22533889a0ff845bfd3ef7890a52ff47d7ce",
    "turn_credit.py": "288b306d92e1d47b71292df9ceb5aabd5a36a4a29f85e15b8c31c315fb42e286",
}


def sha_bytes(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def sha_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for chunk in iter(lambda: stream.read(8 * 1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def canonical_bytes(value: Any) -> bytes:
    return json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=False).encode("utf-8")


def tree_sha(path: Path) -> str:
    digest = hashlib.sha256()
    for file_path in sorted(item for item in path.rglob("*") if item.is_file()):
        relative = file_path.relative_to(path).as_posix().encode("utf-8")
        digest.update(len(relative).to_bytes(8, "big"))
        digest.update(relative)
        digest.update(file_path.stat().st_size.to_bytes(8, "big"))
        with file_path.open("rb") as stream:
            for chunk in iter(lambda: stream.read(1024 * 1024), b""):
                digest.update(chunk)
    return digest.hexdigest()


def rollout_seed(seed: int, task_id: str, schedule_update: int, sample_index: int, turn_index: int) -> int:
    material = (
        f"formal-v23-monday-n36-rollout-v1|{int(seed)}|{task_id}|"
        f"{int(schedule_update)}|{int(sample_index)}|{int(turn_index)}"
    ).encode("utf-8")
    return int.from_bytes(hashlib.sha256(material).digest()[:8], "big") & 0x7FFFFFFF


def write_new(path: Path, payload: bytes) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    fd = os.open(str(path), os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o644)
    try:
        with os.fdopen(fd, "wb", closefd=False) as stream:
            stream.write(payload)
            stream.flush()
            os.fsync(stream.fileno())
    finally:
        os.close(fd)
    parent_fd = os.open(path.parent, os.O_RDONLY)
    try:
        os.fsync(parent_fd)
    finally:
        os.close(parent_fd)


def _versions() -> dict[str, str]:
    names = ("torch", "torchdata", "transformers", "vllm", "peft", "ray", "flash-attn", "pyarrow", "hydra-core", "omegaconf")
    return {name: importlib.metadata.version(name) for name in names}


def _deep_diff(left: Any, right: Any, prefix: str = "") -> set[str]:
    if isinstance(left, dict) and isinstance(right, dict):
        output: set[str] = set()
        for key in sorted(set(left) | set(right)):
            path = f"{prefix}.{key}" if prefix else key
            if key not in left or key not in right:
                output.add(path)
            else:
                output.update(_deep_diff(left[key], right[key], path))
        return output
    if isinstance(left, list) and isinstance(right, list):
        if left == right:
            return set()
        return {prefix}
    return set() if left == right else {prefix}


def _gpu_snapshot() -> list[dict[str, Any]]:
    result = subprocess.run(
        ["nvidia-smi", "--query-gpu=index,name,memory.used,utilization.gpu", "--format=csv,noheader,nounits"],
        check=True,
        capture_output=True,
        text=True,
    )
    rows = []
    for line in result.stdout.strip().splitlines():
        fields = [value.strip() for value in line.split(",")]
        if len(fields) != 4:
            raise RuntimeError(f"unparseable nvidia-smi row: {line}")
        rows.append({"index": int(fields[0]), "name": fields[1], "memory_used_mib": int(fields[2]), "utilization_percent": int(fields[3])})
    if len(rows) != 8 or any(row["name"] != "NVIDIA GeForce RTX 4090" or row["memory_used_mib"] != 0 for row in rows):
        raise RuntimeError(f"expected eight idle RTX 4090 GPUs; observed {rows}")
    return rows


def _validate_external_inputs() -> dict[str, Any]:
    import pyarrow as pa
    import pyarrow.parquet as pq

    if platform.python_version() != "3.12.14":
        raise RuntimeError(f"expected Python 3.12.14, observed {platform.python_version()}")
    if not PYTHON.is_file():
        raise RuntimeError(f"pinned runtime interpreter missing: {PYTHON}")
    fixed_files = {
        N20_MANIFEST_PATH: N20_MANIFEST_SHA256,
        N20_PARQUET_PATH: N20_TRAIN_PARQUET_SHA256,
        EVAL_MANIFEST_PATH: EVAL_MANIFEST_SHA256,
        N20_EVALUATOR_PATH: N20_EVALUATOR_SHA256,
        ACTION_FORMAT_PATH: ACTION_FORMAT_SHA256,
        TASK02_MANIFEST_PATH: TASK02_MANIFEST_SHA256,
        TASK02_CONFIG_PATH: TASK02_CONFIG_SHA256,
        TASK02_TRAIN_SCRIPT_PATH: TASK02_TRAIN_SCRIPT_SHA256,
        TASK02_ADAPTER_PATH: TASK02_ADAPTER_SHA256,
        N20_OVERLAY_TRAIN_SCRIPT_PATH: N20_OVERLAY_TRAIN_SCRIPT_SHA256,
    }
    for path, expected in fixed_files.items():
        if not path.is_file() or sha_file(path) != expected:
            raise RuntimeError(f"fixed input missing or SHA256 mismatch: {path}")

    n20_manifest = json.loads(N20_MANIFEST_PATH.read_text(encoding="utf-8"))
    if n20_manifest.get("canonical_manifest_sha256") != N20_CANONICAL_SHA256:
        raise RuntimeError("N20 canonical manifest identity mismatch")
    tasks = n20_manifest.get("tasks") or []
    if len(tasks) != 20 or [int(task["n20_order"]) for task in tasks] != list(range(1, 21)):
        raise RuntimeError("N20 task manifest must contain the frozen order 1..20")
    task_ids = [str(task["task_id"]) for task in tasks]
    if len(set(task_ids)) != 20:
        raise RuntimeError("N20 task IDs are not unique")

    task02_manifest = json.loads(TASK02_MANIFEST_PATH.read_text(encoding="utf-8"))
    if task02_manifest.get("input_evidence", {}).get("model", {}).get("path") != str(MODEL_PATH):
        raise RuntimeError("TASK02 evidence does not bind the exact Qwen3-8B path")
    model_dir = MODEL_PATH
    if model_dir.is_symlink() or not model_dir.is_dir():
        raise RuntimeError("frozen Qwen3-8B must be an ordinary directory, not a symlink")
    model_files = task02_manifest["input_evidence"]["model"]["files"]
    model_evidence: dict[str, Any] = {}
    for name, expected in sorted(model_files.items()):
        path = model_dir / name
        if not path.is_file() or path.stat().st_size != int(expected["bytes"]) or sha_file(path) != expected["sha256"]:
            raise RuntimeError(f"Qwen3-8B file identity mismatch: {path}")
        model_evidence[name] = {"path": str(path), "bytes": path.stat().st_size, "sha256": expected["sha256"]}

    runtime_files = task02_manifest["input_evidence"]["effective_skyrl_runtime"]
    runtime_evidence: dict[str, Any] = {}
    for name, item in sorted(runtime_files.items()):
        path = Path(item["path"])
        if not path.is_file() or sha_file(path) != item["sha256"]:
            raise RuntimeError(f"effective SkyRL runtime file changed: {path}")
        runtime_evidence[name] = {"path": str(path), "bytes": path.stat().st_size, "sha256": item["sha256"]}
    overlay_dataloader = _task02_dataloader_contract(TASK02_TRAIN_SCRIPT_PATH.read_bytes())

    terminal_overlay_evidence: dict[str, Any] = {}
    observed_overlay_names = {path.name for path in TERMINAL_OVERLAY_ROOT.glob("*.py")}
    if observed_overlay_names != set(TERMINAL_OVERLAY_SHAS):
        raise RuntimeError(
            "effective terminal_rlsd overlay source inventory mismatch: "
            f"expected={sorted(TERMINAL_OVERLAY_SHAS)}, observed={sorted(observed_overlay_names)}"
        )
    for name, expected in sorted(TERMINAL_OVERLAY_SHAS.items()):
        path = TERMINAL_OVERLAY_ROOT / name
        if not path.is_file() or sha_file(path) != expected:
            raise RuntimeError(f"effective terminal_rlsd overlay source hash mismatch: {path}")
        terminal_overlay_evidence[name] = {"path": str(path), "bytes": path.stat().st_size, "sha256": expected}

    source_provenance = [
        json.loads(line)
        for line in N20_SOURCE_PROVENANCE.read_text(encoding="utf-8").splitlines()
        if line.strip()
    ]
    provenance_by_task = {str(row["task_id"]): row for row in source_provenance}
    if len(provenance_by_task) != 20 or set(provenance_by_task) != set(task_ids):
        raise RuntimeError("source-only prompt provenance must cover the exact 20 task identities")

    train_table = pq.read_table(N20_PARQUET_PATH)
    if train_table.num_rows != 20 or train_table.column_names != ["data_source", "prompt", "env_class", "reward_spec", "extra_info"]:
        raise RuntimeError("frozen N20 training Parquet schema/row count mismatch")
    source_rows = train_table.to_pylist()
    row_by_task = {str(row["extra_info"]["task_id"]): row for row in source_rows}
    if len(row_by_task) != 20 or set(row_by_task) != set(task_ids):
        raise RuntimeError("frozen N20 Parquet task identities/order mismatch")
    ordered_rows = [row_by_task[task_id] for task_id in task_ids]

    sif_evidence = []
    source_evidence = []
    prompt_evidence = []
    for order, (task, row) in enumerate(zip(tasks, ordered_rows), start=1):
        info = row["extra_info"]
        if info.get("seed") != 17 or info.get("task_id") != task["task_id"]:
            raise RuntimeError(f"N20 row metadata identity mismatch at order {order}")
        sif_path = Path(str(task["sif_path"]))
        if not sif_path.exists() or str(sif_path.resolve()) != str(task["sif_realpath"]):
            raise RuntimeError(f"frozen SIF symlink/realpath mismatch: {sif_path}")
        sif_digest = sha_file(sif_path)
        sif_bytes = sif_path.stat().st_size
        if sif_digest != task["sif_sha256"] or sif_bytes != int(task["sif_bytes"]):
            raise RuntimeError(f"frozen SIF bytes/SHA mismatch: {sif_path}")
        source_path = Path(str(task["source_path"]))
        if not source_path.is_dir():
            raise RuntimeError(f"frozen source directory missing: {source_path}")
        source_realpath = source_path.resolve()
        source_digest = tree_sha(source_realpath)
        if source_digest != task["source_tree_sha256"]:
            raise RuntimeError(f"frozen source-tree SHA mismatch: {source_path}")
        prompt_digest = sha_bytes(canonical_bytes(row["prompt"]))
        provenance = provenance_by_task[str(task["task_id"])]
        if provenance.get("student_prompt_sha256") != prompt_digest or provenance.get("oracle_guideline_in_prompt") is not False:
            raise RuntimeError(f"frozen student prompt/provenance mismatch: {task['task_id']}")
        if row["prompt"][1].get("content") != info.get("task_instruction"):
            raise RuntimeError(f"student prompt task instruction mismatch: {task['task_id']}")
        sif_evidence.append({"task_id": task["task_id"], "path": str(sif_path), "realpath": str(sif_path.resolve()), "bytes": sif_bytes, "sha256": sif_digest})
        source_evidence.append({"task_id": task["task_id"], "path": str(source_path), "realpath": str(source_realpath), "tree_sha256": source_digest})
        prompt_evidence.append({"task_id": task["task_id"], "sha256": prompt_digest, "oracle_guideline_in_prompt": False})

    eval_bytes = EVAL_MANIFEST_PATH.read_bytes()
    eval_manifest = json.loads(eval_bytes)
    entries = eval_manifest.get("entries") or []
    pairs = [(entry["task_id"], int(entry["eval_slot"])) for entry in entries]
    if len(entries) != 40 or len(set(pairs)) != 40 or {slot for _, slot in pairs} != {0, 1} or {task for task, _ in pairs} != set(task_ids):
        raise RuntimeError("frozen 40-key N20 eval manifest is not a complete task×slot grid")
    if eval_manifest.get("evaluation", {}).get("trajectory_count") != 40:
        raise RuntimeError("frozen N20 endpoint manifest is not 40 trajectories")

    original_config = json.loads(TASK02_CONFIG_PATH.read_text(encoding="utf-8"))
    for field, value in (("trainer.seed", 17), ("turn_credit.seed", 17)):
        obj: Any = original_config
        for part in field.split("."):
            obj = obj[part]
        if obj != value:
            raise RuntimeError(f"TASK02 profile config mismatch at {field}")
    if original_config["trainer"]["resume_mode"] != "none" or original_config["trainer"]["resume_path"] is not None:
        raise RuntimeError("TASK02 profile configuration must be pristine-resume mode")
    if original_config["trainer"]["policy"]["model"]["path"] != str(MODEL_PATH):
        raise RuntimeError("TASK02 trainer config model path mismatch")
    if original_config["trainer"]["turn_credit"]["condition"] != "grpo":
        raise RuntimeError("TASK02 base config is not GRPO")
    if original_config["generator"]["max_turns"] != 8 or original_config["generator"]["n_samples_per_prompt"] != 4:
        raise RuntimeError("TASK02 H8/four-sample configuration mismatch")
    if original_config["generator"]["max_input_length"] != 36608 or original_config["generator"]["sampling_params"]["max_generate_length"] != 4096:
        raise RuntimeError("TASK02 context/generation budget mismatch")
    if original_config["trainer"]["policy"]["sequence_parallel_size"] != 2 or original_config["generator"]["inference_engine_tensor_parallel_size"] != 4:
        raise RuntimeError("TASK02 SP2/TP4 runtime mismatch")
    if (
        int(original_config["trainer"]["train_batch_size"]) != 4
        or int(original_config["trainer"]["epochs"]) != 1
        or int(original_config["trainer"]["seed"]) != 17
    ):
        raise RuntimeError("TASK02 training loader batch/epoch/seed differs from the frozen TASK03 schedule")

    free_bytes = shutil.disk_usage("/mnt/data").free
    projected_free = free_bytes - TASK03_TASK04_PROJECTED_BYTES
    if projected_free < DISK_GUARD_BYTES:
        raise RuntimeError(
            "projected TASK03+TASK04 disk guard failed: "
            f"free={free_bytes}, planned={TASK03_TASK04_PROJECTED_BYTES}, "
            f"projected={projected_free} < {DISK_GUARD_BYTES}"
        )
    gpus = _gpu_snapshot()
    package_versions = _versions()
    return {
        "n20_manifest": {"path": str(N20_MANIFEST_PATH), "raw_sha256": N20_MANIFEST_SHA256, "canonical_sha256": N20_CANONICAL_SHA256},
        "n20_training_parquet": {"path": str(N20_PARQUET_PATH), "bytes": N20_PARQUET_PATH.stat().st_size, "raw_sha256": N20_TRAIN_PARQUET_SHA256, "rows": 20},
        "n20_eval_manifest": {"path": str(EVAL_MANIFEST_PATH), "bytes": len(eval_bytes), "raw_sha256": EVAL_MANIFEST_SHA256, "keys": 40},
        "task02_profile_manifest": {"path": str(TASK02_MANIFEST_PATH), "sha256": TASK02_MANIFEST_SHA256},
        "model": {"path": str(MODEL_PATH), "realpath": str(MODEL_PATH.resolve()), "files": model_evidence},
        "sif_assets": sif_evidence,
        "source_trees": source_evidence,
        "student_prompts": prompt_evidence,
        "effective_skyrl_runtime": runtime_evidence,
        "effective_terminal_rlsd_overlay": terminal_overlay_evidence,
        "action_format_module": {
            "path": str(ACTION_FORMAT_PATH),
            "bytes": ACTION_FORMAT_PATH.stat().st_size,
            "sha256": ACTION_FORMAT_SHA256,
        },
        "frozen_endpoint_evaluator_source": {
            "path": str(N20_EVALUATOR_PATH),
            "bytes": N20_EVALUATOR_PATH.stat().st_size,
            "sha256": N20_EVALUATOR_SHA256,
        },
        "task02_runtime_overlay_training_module": {
            "path": str(N20_OVERLAY_TRAIN_SCRIPT_PATH),
            "bytes": N20_OVERLAY_TRAIN_SCRIPT_PATH.stat().st_size,
            "sha256": N20_OVERLAY_TRAIN_SCRIPT_SHA256,
        },
        "effective_training_dataloader": overlay_dataloader,
        "runtime": {"python": str(PYTHON), "python_version": platform.python_version(), "packages": package_versions},
        "preparation_snapshot": {
            "free_disk_bytes": free_bytes,
            "planned_task03_task04_bytes_with_contingency": TASK03_TASK04_PROJECTED_BYTES,
            "projected_free_disk_bytes": projected_free,
            "disk_guard_bytes": DISK_GUARD_BYTES,
            "gpus": gpus,
        },
        "parquet_schema": str(train_table.schema),
    }


def _historical_seeds(task_ids: list[str]) -> tuple[set[int], set[int], int]:
    observed: set[int] = set()
    namespaces = {1, 2, 3, 4, 5, 10001}
    event_files = 0
    for path in (N20_ROOT / "runs").rglob("accounting.jsonl"):
        event_files += 1
        with path.open(encoding="utf-8", errors="replace") as stream:
            for line in stream:
                try:
                    event = json.loads(line)
                except json.JSONDecodeError:
                    continue
                if not isinstance(event, dict):
                    continue
                if event.get("request_seed") is not None:
                    observed.add(int(event["request_seed"]))
                if all(key in event for key in ("task_id", "schedule_update", "sample_index", "turn_index", "request_seed")):
                    expected = rollout_seed(17, str(event["task_id"]), int(event["schedule_update"]), int(event["sample_index"]), int(event["turn_index"]))
                    if expected != int(event["request_seed"]):
                        raise RuntimeError(f"historical rollout seed formula mismatch in {path}")
                namespace_value = event.get("schedule_update_namespace", event.get("schedule_update"))
                if namespace_value is not None:
                    value = int(namespace_value)
                    if 0 < value < 20001:
                        namespaces.add(value)
    task02_seed_map = json.loads(TASK02_SEED_MAP_PATH.read_text(encoding="utf-8"))
    if task02_seed_map.get("schedule_update") != 10001 or task02_seed_map.get("seed") != 17:
        raise RuntimeError("TASK02 rollout seed map identity mismatch")
    observed.update(int(value) for value in task02_seed_map.get("seeds", []))
    theoretical = {
        rollout_seed(17, task_id, namespace, sample, turn)
        for namespace in namespaces
        for task_id in task_ids
        for sample in range(4)
        for turn in range(8)
    }
    return observed, theoretical, event_files


def _make_seed_schedule(task_ids: list[str]) -> tuple[list[dict[str, Any]], list[dict[str, Any]], dict[int, list[str]]]:
    presentations: list[dict[str, Any]] = []
    seed_rows: list[dict[str, Any]] = []
    batch_map: dict[int, list[str]] = {}
    for cycle in range(4):
        for batch in range(5):
            protocol_update = cycle * 5 + batch + 1
            namespace = ROLL_OUT_NAMESPACES[protocol_update - 1]
            ids = task_ids[batch * 4 : batch * 4 + 4]
            if len(ids) != 4:
                raise RuntimeError("each rollout-batch update must have exactly four tasks")
            batch_map[protocol_update] = ids
            for task_position, task_id in enumerate(ids):
                presentations.append({
                    "protocol_update": protocol_update,
                    "schedule_update_namespace": namespace,
                    "cycle": cycle + 1,
                    "within_cycle_task_order": batch * 4 + task_position + 1,
                    "task_id": task_id,
                    "samples_per_task": 4,
                    "max_turns": 8,
                })
                for sample in range(4):
                    for turn in range(8):
                        seed_rows.append({
                            "trainer_seed": 17,
                            "protocol_update": protocol_update,
                            "schedule_update_namespace": namespace,
                            "task_id": task_id,
                            "sample_index": sample,
                            "turn_index": turn,
                            "request_seed": rollout_seed(17, task_id, namespace, sample, turn),
                        })
    if len(presentations) != 80 or len(seed_rows) != 2560:
        raise RuntimeError("TASK03 schedule must be 80 presentations and 2560 request-seed keys")
    if len({row["request_seed"] for row in seed_rows}) != 2560:
        raise RuntimeError("TASK03 request seed values are not unique")
    return presentations, seed_rows, batch_map


def _validate_eval_seed_grid(entries: list[dict[str, Any]]) -> set[int]:
    pairs = [(str(entry["task_id"]), int(entry["eval_slot"])) for entry in entries]
    observed = {int(entry["eval_seed"]) for entry in entries}
    expected = {
        170000 + int(entry["n20_task_order"]) * 10 + int(entry["eval_slot"])
        for entry in entries
    }
    if len(entries) != 40 or len(set(pairs)) != 40:
        raise RuntimeError("frozen endpoint evaluation keys are not 40 unique task×slot pairs")
    if {slot for _, slot in pairs} != {0, 1}:
        raise RuntimeError("frozen endpoint evaluation slots must be exactly 0 and 1")
    if observed != expected or len(observed) != 40:
        raise RuntimeError("frozen 40-key endpoint eval seeds do not match the preregistered formula")
    return observed


def _task02_dataloader_contract(source: bytes) -> dict[str, Any]:
    """Prove the effective mixin loader, not the shadowed upstream loader."""
    import ast

    module = ast.parse(source.decode("utf-8", errors="strict"))
    classes = [node for node in ast.walk(module) if isinstance(node, ast.ClassDef)]
    mixins = [node for node in classes if node.name == "TurnCreditTrainerMixin"]
    trainers = [node for node in classes if node.name == "TurnCreditTrainer"]
    mixin = mixins[0] if len(mixins) == 1 else None
    trainer = trainers[0] if len(trainers) == 1 else None
    if mixin is None or trainer is None or not trainer.bases:
        raise RuntimeError("TASK02 training overlay lacks the expected trainer/mixin classes")
    if not isinstance(trainer.bases[0], ast.Name) or trainer.bases[0].id != "TurnCreditTrainerMixin":
        raise RuntimeError("effective TurnCreditTrainer MRO does not select the frozen dataloader mixin first")
    method = next(
        (node for node in mixin.body if isinstance(node, ast.FunctionDef) and node.name == "build_dataloader"),
        None,
    )
    if method is None:
        raise RuntimeError("TASK02 training overlay does not define its effective build_dataloader")
    calls = [
        node for node in ast.walk(method)
        if isinstance(node, ast.Call)
        and (
            (isinstance(node.func, ast.Name) and node.func.id == "StatefulDataLoader")
            or (isinstance(node.func, ast.Attribute) and node.func.attr == "StatefulDataLoader")
        )
    ]
    if len(calls) != 1:
        raise RuntimeError("expected exactly one effective StatefulDataLoader constructor")
    kwargs = {keyword.arg: keyword.value for keyword in calls[0].keywords if keyword.arg is not None}
    expected_batch_size = ast.parse(
        "self.cfg.trainer.train_batch_size if is_train else self.cfg.trainer.eval_batch_size",
        mode="eval",
    ).body
    batch_size_assignments = [
        node for node in ast.walk(method)
        if isinstance(node, ast.Assign)
        and any(isinstance(target, ast.Name) and target.id == "batch_size" for target in node.targets)
    ]
    if (
        len(batch_size_assignments) != 1
        or ast.dump(batch_size_assignments[0].value, include_attributes=False)
        != ast.dump(expected_batch_size, include_attributes=False)
        or not isinstance(kwargs.get("batch_size"), ast.Name)
        or kwargs["batch_size"].id != "batch_size"
    ):
        raise RuntimeError("effective TASK02 dataloader batch-size selection changed")
    for name, value in (("shuffle", False), ("num_workers", 0)):
        observed = kwargs.get(name)
        if not isinstance(observed, ast.Constant) or observed.value != value:
            raise RuntimeError(f"effective TASK02 dataloader {name} must remain {value!r}")
    if not isinstance(kwargs.get("generator"), ast.Name) or kwargs["generator"].id != "seeded_generator":
        raise RuntimeError("effective TASK02 dataloader generator contract changed")
    collate = kwargs.get("collate_fn")
    if not isinstance(collate, ast.Attribute) or collate.attr != "collate_fn":
        raise RuntimeError("effective TASK02 dataloader collate function changed")
    drop_last = kwargs.get("drop_last")
    if not (
        isinstance(drop_last, ast.IfExp)
        and isinstance(drop_last.test, ast.Name) and drop_last.test.id == "is_train"
        and isinstance(drop_last.body, ast.Constant) and drop_last.body.value is True
        and isinstance(drop_last.orelse, ast.Constant) and drop_last.orelse.value is False
    ):
        raise RuntimeError("effective TASK02 dataloader drop_last behavior changed")
    manual_seed_calls = [
        node for node in ast.walk(method)
        if isinstance(node, ast.Call)
        and isinstance(node.func, ast.Attribute) and node.func.attr == "manual_seed"
    ]
    expected_seed = ast.parse("self.cfg.trainer.seed", mode="eval").body
    if (
        len(manual_seed_calls) != 1
        or len(manual_seed_calls[0].args) != 1
        or ast.dump(manual_seed_calls[0].args[0], include_attributes=False)
        != ast.dump(expected_seed, include_attributes=False)
    ):
        raise RuntimeError("effective TASK02 dataloader seed no longer comes from cfg.trainer.seed")
    return {
        "source_sha256": sha_bytes(source),
        "effective_class_mro": ["TurnCreditTrainerMixin", "RayPPOTrainer"],
        "implementation": "TASK02 TurnCreditTrainerMixin.build_dataloader",
        "shuffle": False,
        "num_workers": 0,
        "batch_size": "cfg.trainer.train_batch_size for train; eval_batch_size otherwise",
        "drop_last": "true for train; false for eval",
        "generator_seed": "cfg.trainer.seed",
        "row_order": "frozen Parquet order; no sampler permutation",
    }


def _prepare_training_rows(source_rows: list[dict[str, Any]], presentations: list[dict[str, Any]], task_ids: list[str]) -> list[dict[str, Any]]:
    import copy

    source_by_id = {str(row["extra_info"]["task_id"]): row for row in source_rows}
    result = []
    for presentation in presentations:
        row = copy.deepcopy(source_by_id[presentation["task_id"]])
        info = row["extra_info"]
        if int(info.get("seed", -1)) != 17:
            raise RuntimeError("training source row seed changed")
        info["schedule_update"] = int(presentation["schedule_update_namespace"])
        replaced = 0
        binds = []
        for bind in info["instance_binds"]:
            parts = bind.split(":")
            if len(parts) >= 3 and parts[1] == "/root/formal-v23-logs":
                parts[0] = str(TASK03_ROOT / "runtime/relay_logs")
                replaced += 1
            binds.append(":".join(parts))
        if replaced != 1:
            raise RuntimeError(f"expected exactly one isolated relay-log bind for {presentation['task_id']}, got {replaced}")
        info["instance_binds"] = binds
        if info.get("oracle_guideline") and info["oracle_guideline"] in json.dumps(row["prompt"], ensure_ascii=False):
            raise RuntimeError("teacher-only guideline leaked into student prompt")
        result.append(row)
    expected_batches = [task_ids[index : index + 4] for index in range(0, 20, 4)] * 4
    observed_batches = [
        [str(result[index + offset]["extra_info"]["task_id"]) for offset in range(4)]
        for index in range(0, 80, 4)
    ]
    if observed_batches != expected_batches:
        raise RuntimeError("80 training rows do not form the frozen 20 batches × 4 task order")
    for batch_index, namespace in enumerate(ROLL_OUT_NAMESPACES):
        start = batch_index * 4
        if any(int(result[start + offset]["extra_info"]["schedule_update"]) != namespace for offset in range(4)):
            raise RuntimeError("one optimizer batch contains mixed schedule namespaces")
    return result


def _patched_train_script(source: bytes) -> bytes:
    text = source.decode("utf-8", errors="strict")
    if sha_bytes(source) != TASK02_TRAIN_SCRIPT_SHA256:
        raise RuntimeError("source training script hash mismatch before TASK03 overlay")

    worker_anchor = """                    status = super().training_step(\n                        experience,\n                        global_step,\n                        local_step,\n                        accumulation_steps,\n                    )\n                    if terminal_rlsd_enabled:\n"""
    worker_replacement = """                    optimizer_event_path = self.cfg.trainer.get("turn_credit", {}).get("optimizer_event_path")\n                    if not optimizer_event_path:\n                        raise RuntimeError("TASK03 requires a frozen optimizer_event_path before policy training")\n                    status = super().training_step(\n                        experience,\n                        global_step,\n                        local_step,\n                        accumulation_steps,\n                    )\n                    from task03_optimizer_contract import optimizer_event\n                    import torch\n                    event = optimizer_event(\n                        global_step=int(global_step),\n                        local_step=int(local_step),\n                        accumulation_steps=int(accumulation_steps),\n                        distributed_rank=int(torch.distributed.get_rank()),\n                        raw_grad_norm=status.get("raw_grad_norm"),\n                    )\n                    if event is not None:\n                        _append_identity_evidence(str(optimizer_event_path), event)\n                        if event["event"] != "optimizer_step_success":\n                            raise RuntimeError(f"TASK03 optimizer-step attestation failed: {event}")\n                    if terminal_rlsd_enabled:\n"""
    if text.count(worker_anchor) != 1:
        raise RuntimeError(f"TASK03 worker patch anchor occurrence mismatch: {text.count(worker_anchor)}")
    text = text.replace(worker_anchor, worker_replacement, 1)

    mixin_anchor = """                if sign_source is None or float(sign_source) < 0.999999:\n                    raise RuntimeError("HINDSIGHT_RLSD token direction was not verified as A_turn")\n        return result\n\n    def _append_pilot_accounting_event(self, event: dict[str, Any]) -> None:\n"""
    mixin_replacement = """                if sign_source is None or float(sign_source) < 0.999999:\n                    raise RuntimeError("HINDSIGHT_RLSD token direction was not verified as A_turn")\n        self._save_task03_milestone_if_due()\n        return result\n\n    def _save_task03_milestone_if_due(self) -> None:\n        import json\n        from pathlib import Path\n        from task03_optimizer_contract import MILESTONE_STEPS, milestone_save_action, validate_success_step_sequence\n\n        step = int(self.global_step)\n        configured = tuple(int(value) for value in self.cfg.trainer.get("turn_credit", {}).get("checkpoint_steps", []))\n        if configured != MILESTONE_STEPS:\n            raise RuntimeError(f"TASK03 checkpoint schedule changed: {configured}")\n        optimizer_path = Path(str(self.cfg.trainer.turn_credit.optimizer_event_path))\n        if not optimizer_path.is_file():\n            raise RuntimeError("TASK03 optimizer event ledger missing before checkpoint decision")\n        events = [json.loads(line) for line in optimizer_path.read_text(encoding="utf-8").splitlines() if line.strip()]\n        validate_success_step_sequence(events, step)\n        ckpt_root = Path(str(self.cfg.trainer.ckpt_path))\n        export_root = Path(str(self.cfg.trainer.export_path))\n        existing_ckpts = tuple(sorted(int(path.name.removeprefix("global_step_")) for path in ckpt_root.glob("global_step_*") if path.is_dir() and path.name.removeprefix("global_step_").isdigit()))\n        existing_exports = tuple(sorted(int(path.name.removeprefix("global_step_")) for path in export_root.glob("global_step_*") if path.is_dir() and path.name.removeprefix("global_step_").isdigit()))\n        desired = milestone_save_action(global_step=step, existing_checkpoint_steps=existing_ckpts, existing_export_steps=existing_exports)\n        if step not in MILESTONE_STEPS:\n            return\n        checkpoint_dir = ckpt_root / f"global_step_{step}"\n        export_dir = export_root / f"global_step_{step}"\n        if checkpoint_dir.exists() or export_dir.exists():\n            raise RuntimeError(f"TASK03 milestone path already exists; refusing overwrite at step {step}")\n        self.save_checkpoints()\n        required_checkpoint = [checkpoint_dir / "data.pt", checkpoint_dir / "trainer_state.pt"]\n        required_checkpoint.extend(checkpoint_dir / "policy" / f"model_world_size_4_rank_{rank}.pt" for rank in range(4))\n        required_checkpoint.extend(checkpoint_dir / "policy" / f"optim_world_size_4_rank_{rank}.pt" for rank in range(4))\n        required_checkpoint.extend(checkpoint_dir / "policy" / f"extra_state_world_size_4_rank_{rank}.pt" for rank in range(4))\n        missing = [str(path) for path in required_checkpoint if not path.is_file()]\n        if missing:\n            raise RuntimeError(f"TASK03 resumable checkpoint incomplete at step {step}: {missing}")\n        self.save_models()\n        export_policy = export_dir / "policy"\n        if not (export_policy / "config.json").is_file() or not (export_policy / "model.safetensors.index.json").is_file():\n            raise RuntimeError(f"TASK03 HF policy export incomplete at step {step}")\n        after_ckpts = tuple(sorted(int(path.name.removeprefix("global_step_")) for path in ckpt_root.glob("global_step_*") if path.is_dir() and path.name.removeprefix("global_step_").isdigit()))\n        after_exports = tuple(sorted(int(path.name.removeprefix("global_step_")) for path in export_root.glob("global_step_*") if path.is_dir() and path.name.removeprefix("global_step_").isdigit()))\n        if after_ckpts != desired or after_exports != desired:\n            raise RuntimeError(f"TASK03 checkpoint/export retention mismatch at {step}: checkpoints={after_ckpts}, exports={after_exports}, expected={desired}")\n        self._append_pilot_accounting_event({\n            "event": "task03_checkpoint_export_pair_saved",\n            "protocol_update": step,\n            "optimizer_success_events": len([item for item in events if item.get("event") == "optimizer_step_success"]),\n            "checkpoint_path": str(checkpoint_dir),\n            "export_path": str(export_policy),\n            "retained_checkpoint_steps": list(after_ckpts),\n            "retained_export_steps": list(after_exports),\n        })\n\n    def _append_pilot_accounting_event(self, event: dict[str, Any]) -> None:\n"""
    if text.count(mixin_anchor) != 1:
        raise RuntimeError(f"TASK03 checkpoint patch anchor occurrence mismatch: {text.count(mixin_anchor)}")
    text = text.replace(mixin_anchor, mixin_replacement, 1)

    checkpoint_import_anchor = (
        "        from task03_optimizer_contract import MILESTONE_STEPS, milestone_save_action, "
        "validate_success_step_sequence\n"
    )
    checkpoint_import_replacement = (
        "        from task03_optimizer_contract import (\n"
        "            DISK_GUARD_BYTES, MILESTONE_STEPS, milestone_save_action,\n"
        "            projected_free_bytes, validate_success_step_sequence,\n"
        "        )\n"
    )
    if text.count(checkpoint_import_anchor) != 1:
        raise RuntimeError("TASK03 checkpoint import patch anchor occurrence mismatch")
    text = text.replace(checkpoint_import_anchor, checkpoint_import_replacement, 1)

    before_save_anchor = (
        "        if step not in MILESTONE_STEPS:\n"
        "            return\n"
        "        checkpoint_dir = ckpt_root / f\"global_step_{step}\"\n"
    )
    before_save_replacement = (
        "        if step not in MILESTONE_STEPS:\n"
        "            return\n"
        "        import shutil\n"
        "        free_before = shutil.disk_usage(\"/mnt/data\").free\n"
        "        projected_before = projected_free_bytes(free_before, existing_ckpts)\n"
        "        if projected_before < DISK_GUARD_BYTES:\n"
        "            self._append_pilot_accounting_event({\n"
        "                \"event\": \"task03_disk_guard_failed\", \"stage\": \"before_checkpoint_export_pair\",\n"
        "                \"protocol_update\": step, \"free_bytes\": free_before,\n"
        "                \"projected_remaining_bytes\": free_before - projected_before,\n"
        "                \"projected_free_bytes\": projected_before, \"guard_bytes\": DISK_GUARD_BYTES,\n"
        "            })\n"
        "            raise RuntimeError(f\"TASK03 disk guard failed before checkpoint/export at update {step}\")\n"
        "        checkpoint_dir = ckpt_root / f\"global_step_{step}\"\n"
    )
    if text.count(before_save_anchor) != 1:
        raise RuntimeError("TASK03 checkpoint pre-save disk-guard anchor occurrence mismatch")
    text = text.replace(before_save_anchor, before_save_replacement, 1)

    after_save_anchor = (
        "        if after_ckpts != desired or after_exports != desired:\n"
        "            raise RuntimeError(f\"TASK03 checkpoint/export retention mismatch at {step}: checkpoints={after_ckpts}, exports={after_exports}, expected={desired}\")\n"
        "        self._append_pilot_accounting_event({\n"
    )
    after_save_replacement = (
        "        if after_ckpts != desired or after_exports != desired:\n"
        "            raise RuntimeError(f\"TASK03 checkpoint/export retention mismatch at {step}: checkpoints={after_ckpts}, exports={after_exports}, expected={desired}\")\n"
        "        free_after = shutil.disk_usage(\"/mnt/data\").free\n"
        "        projected_after = projected_free_bytes(free_after, after_ckpts)\n"
        "        if projected_after < DISK_GUARD_BYTES:\n"
        "            self._append_pilot_accounting_event({\n"
        "                \"event\": \"task03_disk_guard_failed\", \"stage\": \"after_checkpoint_export_pair\",\n"
        "                \"protocol_update\": step, \"free_bytes\": free_after,\n"
        "                \"projected_remaining_bytes\": free_after - projected_after,\n"
        "                \"projected_free_bytes\": projected_after, \"guard_bytes\": DISK_GUARD_BYTES,\n"
        "            })\n"
        "            raise RuntimeError(f\"TASK03 disk guard failed after checkpoint/export at update {step}\")\n"
        "        self._append_pilot_accounting_event({\n"
    )
    if text.count(after_save_anchor) != 1:
        raise RuntimeError("TASK03 checkpoint post-save disk-guard anchor occurrence mismatch")
    text = text.replace(after_save_anchor, after_save_replacement, 1)
    checkpoint_event_anchor = (
        "            \"retained_export_steps\": list(after_exports),\n"
        "        })\n"
    )
    checkpoint_event_replacement = (
        "            \"retained_export_steps\": list(after_exports),\n"
        "            \"free_bytes_before\": free_before,\n"
        "            \"projected_free_bytes_before\": projected_before,\n"
        "            \"free_bytes_after\": free_after,\n"
        "            \"projected_free_bytes_after\": projected_after,\n"
        "            \"disk_guard_bytes\": DISK_GUARD_BYTES,\n"
        "        })\n"
    )
    if text.count(checkpoint_event_anchor) != 1:
        raise RuntimeError("TASK03 checkpoint event disk-snapshot anchor occurrence mismatch")
    text = text.replace(checkpoint_event_anchor, checkpoint_event_replacement, 1)
    import ast

    ast.parse(text)
    return text.encode("utf-8")


def _patched_eval_script(source: bytes) -> bytes:
    """Parameterize the already-frozen N20 evaluator without changing its contract."""
    if sha_bytes(source) != N20_EVALUATOR_SHA256:
        raise RuntimeError("frozen N20 evaluator source hash mismatch before TASK03 adapter")
    text = source.decode("utf-8", errors="strict")
    start = text.index('ROOT = Path("')
    end = text.index("EXTRA_INFO_ALLOWLIST = (")
    constants = f'''TASK03_ROOT = Path("{TASK03_ROOT}")
N20_ROOT = Path("{N20_ROOT}")
ROOT = TASK03_ROOT
MANIFEST = TASK03_ROOT / "manifests/task03_eval_manifest.json"
TRAIN_PARQUET = N20_ROOT / "data/train20_seed17.parquet"
BASE_MODEL = Path("{MODEL_PATH}")
MODEL = BASE_MODEL
EXPECTED_MANIFEST_SHA256 = "{EVAL_MANIFEST_SHA256}"
EXPECTED_PARQUET_SHA256 = "{N20_TRAIN_PARQUET_SHA256}"
EXPECTED_MODEL_CONFIG_SHA256 = "f7c4eadfbbf522470667b797a3c89be2524832d2d599797248dc304fff447c30"
EXPECTED_ENV_CLASS = "termigen_formal_v23_h8_screen"
MAX_INPUT_TOKENS = 36608
MAX_GENERATE_TOKENS_PER_TURN = 4096
MAX_TURNS = 8
MAX_OUTPUT_CHARS = 20000
DISK_GUARD_BYTES = {DISK_GUARD_BYTES}
CONDITION = ""
RUN_DIR: Path | None = None
PREFLIGHT_PATH: Path | None = None
EVAL_TARGETS = {{
    "TASK03_BASE_RUNTIME_MATCHED": (BASE_MODEL, TASK03_ROOT / "runs/eval_base_reference"),
    "TASK03_GRPO_UPDATE_5": (TASK03_ROOT / "runs/task03_grpo_seed17_fullft_20updates/exports/global_step_5/policy", TASK03_ROOT / "runs/eval_step_05"),
    "TASK03_GRPO_UPDATE_10": (TASK03_ROOT / "runs/task03_grpo_seed17_fullft_20updates/exports/global_step_10/policy", TASK03_ROOT / "runs/eval_step_10"),
    "TASK03_GRPO_UPDATE_20": (TASK03_ROOT / "runs/task03_grpo_seed17_fullft_20updates/exports/global_step_20/policy", TASK03_ROOT / "runs/eval_step_20"),
}}


def configure_eval_target(condition: str) -> None:
    global CONDITION, MODEL, RUN_DIR, PREFLIGHT_PATH
    if condition not in EVAL_TARGETS:
        raise ValueError(f"unknown TASK03 evaluation condition: {{condition}}")
    CONDITION = condition
    MODEL, RUN_DIR = EVAL_TARGETS[condition]
    PREFLIGHT_PATH = TASK03_ROOT / "preflight" / f"{{condition.lower()}}_preflight.json"


def model_free_model_identity() -> dict[str, Any]:
    if MODEL.is_symlink() or not MODEL.is_dir():
        raise RuntimeError(f"evaluation model must be an ordinary directory: {{MODEL}}")
    config_path = MODEL / "config.json"
    if not config_path.is_file():
        raise RuntimeError(f"evaluation model config missing: {{config_path}}")
    config_sha = sha_file(config_path)
    if MODEL == BASE_MODEL:
        if config_sha != EXPECTED_MODEL_CONFIG_SHA256:
            raise RuntimeError("frozen Qwen3-8B config SHA256 mismatch")
        return {{"path": str(MODEL), "config_sha256": config_sha, "weight_index_sha256": None, "weight_shards": []}}

    allowed = {{path.resolve() for path, _ in EVAL_TARGETS.values() if path != BASE_MODEL}}
    if MODEL.resolve() not in allowed:
        raise RuntimeError(f"evaluation checkpoint path is outside the frozen TASK03 allowlist: {{MODEL}}")
    index_path = MODEL / "model.safetensors.index.json"
    if not index_path.is_file():
        raise RuntimeError(f"TASK03 HF export index missing: {{index_path}}")
    index = json.loads(index_path.read_text(encoding="utf-8"))
    weight_map = index.get("weight_map")
    if not isinstance(weight_map, dict) or not weight_map:
        raise RuntimeError("TASK03 HF export has an empty/invalid safetensors weight_map")
    expected_keys = set(weight_map)
    observed_keys: set[str] = set()
    shard_rows = []
    for shard_name in sorted(set(weight_map.values())):
        shard_rel = Path(str(shard_name))
        if shard_rel.is_absolute() or ".." in shard_rel.parts:
            raise RuntimeError(f"unsafe TASK03 shard path in export index: {{shard_name}}")
        shard_path = MODEL / shard_rel
        if not shard_path.is_file() or shard_path.is_symlink():
            raise RuntimeError(f"TASK03 HF export shard missing or symlinked: {{shard_path}}")
        from safetensors import safe_open
        with safe_open(str(shard_path), framework="pt", device="cpu") as handle:
            shard_keys = set(handle.keys())
        if observed_keys & shard_keys:
            raise RuntimeError("duplicate tensor keys across TASK03 safetensors shards")
        observed_keys.update(shard_keys)
        shard_rows.append({{"path": str(shard_path), "bytes": shard_path.stat().st_size, "sha256": sha_file(shard_path), "tensor_count": len(shard_keys)}})
    if observed_keys != expected_keys:
        raise RuntimeError("TASK03 safetensors shard tensor keys do not exactly match the export index")
    from transformers import AutoConfig
    AutoConfig.from_pretrained(str(MODEL), local_files_only=True, trust_remote_code=False)
    return {{"path": str(MODEL), "config_sha256": config_sha, "weight_index_sha256": sha_file(index_path), "weight_shards": shard_rows}}


'''
    text = text[:start] + constants + text[end:]

    replacements = {
        'if recorded_preflight != preflight:\n        raise RuntimeError("BASE preflight record does not match current frozen identities")':
            'stable_recorded = {key: value for key, value in recorded_preflight.items() if key != "free_bytes"}\n    stable_current = {key: value for key, value in preflight.items() if key != "free_bytes"}\n    if stable_recorded != stable_current:\n        raise RuntimeError("TASK03 preflight record does not match current frozen identities")',
        'if manifest.get("model", {}).get("id") != "Qwen3-8B" or Path(manifest["model"]["path"]) != MODEL:':
            'if manifest.get("model", {}).get("id") != "Qwen3-8B" or Path(manifest["model"]["path"]) != BASE_MODEL:',
        'if sha_file(MODEL / "config.json") != EXPECTED_MODEL_CONFIG_SHA256:\n        raise RuntimeError("frozen Qwen3-8B config SHA256 mismatch")':
            'if sha_file(BASE_MODEL / "config.json") != EXPECTED_MODEL_CONFIG_SHA256:\n        raise RuntimeError("frozen Qwen3-8B config SHA256 mismatch")\n    model_identity = model_free_model_identity()',
        'raw_tokenizer = AutoTokenizer.from_pretrained(str(MODEL), local_files_only=True, use_fast=True)':
            'raw_tokenizer = AutoTokenizer.from_pretrained(str(BASE_MODEL), local_files_only=True, use_fast=True)',
        '"model_config_sha256": EXPECTED_MODEL_CONFIG_SHA256,\n        "qualified_tasks"':
            '"model_config_sha256": EXPECTED_MODEL_CONFIG_SHA256,\n        "evaluation_model_identity": model_identity,\n        "condition": CONDITION,\n        "qualified_tasks"',
        '"condition": "BASE_QWEN3_8B_ZERO_UPDATE",': '"condition": CONDITION,',
        '"N20_BASE_QWEN3_8B_ZERO_UPDATE_EVAL_COMPLETE"': 'f"{CONDITION}_EVAL_COMPLETE"',
        '"IN_POOL_PRELIMINARY_BASELINE"': '"IN_POOL_PRELIMINARY_TASK03_ENDPOINT"',
        '"blind_evaluation_trajectories": 0,\n            "terminal_bench_trajectories": 0,':
            '"blind_evaluation_trajectories": 0,\n            "formal_evaluation_trajectories": 0,\n            "terminal_bench_trajectories": 0,',
        'if not isinstance(saved_preflight, dict) or saved_preflight.get("status") != "N20_BASE_EVAL_MODEL_FREE_PREFLIGHT_PASS":':
            'if not isinstance(saved_preflight, dict) or saved_preflight.get("status") != "TASK03_EVAL_MODEL_FREE_PREFLIGHT_PASS":',
        '"status": "N20_BASE_EVAL_MODEL_FREE_PREFLIGHT_PASS",': '"status": "TASK03_EVAL_MODEL_FREE_PREFLIGHT_PASS",',
        'runtime_root = ROOT / "runtime" / "n20_adapter_module_probe" / probe_id':
            'runtime_root = ROOT / "preflight" / "n20_adapter_module_probe" / probe_id',
    }
    for old, new in replacements.items():
        if old not in text:
            raise RuntimeError(f"TASK03 eval source patch anchor missing: {old[:100]!r}")
        text = text.replace(old, new)

    main_anchor = '''    parser.add_argument("--preflight-only", action="store_true")
    parser.add_argument("--run-base", action="store_true")
    args = parser.parse_args()
    if args.preflight_only == args.run_base:
        parser.error("choose exactly one of --preflight-only or --run-base")
'''
    main_replacement = '''    parser.add_argument("--preflight-only", action="store_true")
    parser.add_argument("--run-eval", action="store_true")
    parser.add_argument("--condition", required=True, choices=sorted(EVAL_TARGETS))
    args = parser.parse_args()
    if args.preflight_only == args.run_eval:
        parser.error("choose exactly one of --preflight-only or --run-eval")
    configure_eval_target(args.condition)
'''
    if text.count(main_anchor) != 1:
        raise RuntimeError("TASK03 eval CLI patch anchor occurrence mismatch")
    text = text.replace(main_anchor, main_replacement, 1)
    text = text.replace('run_base(manifest, entries, rows, report)', 'run_base(manifest, entries, rows, report)')
    text = text.replace('"BASE eval preflight record is missing"', '"TASK03 eval model-free preflight record is missing"')
    text = text.replace('"BASE eval output already exists; refusing any rerun: {RUN_DIR}"', '"TASK03 eval output already exists; refusing any rerun: {RUN_DIR}"')
    text = text.replace('"BASE eval preflight record already exists; refusing overwrite: {PREFLIGHT_PATH}"', '"TASK03 eval preflight record already exists; refusing overwrite: {PREFLIGHT_PATH}"')
    import ast

    ast.parse(text)
    return text.encode("utf-8")


def _task03_eval_launcher() -> bytes:
    return f'''#!/usr/bin/env bash
set -euo pipefail
ROOT="{TASK03_ROOT}"
PYTHON="{PYTHON}"
EVALUATOR="$ROOT/runtime/task03_eval.py"
AUTH="$ROOT/status/TASK03_MODEL_CALL_AUTHORIZED.json"
CONDITION="${{1:-}}"
case "$CONDITION" in
  TASK03_BASE_RUNTIME_MATCHED) RUN="$ROOT/runs/eval_base_reference" ;;
  TASK03_GRPO_UPDATE_5) RUN="$ROOT/runs/eval_step_05" ;;
  TASK03_GRPO_UPDATE_10) RUN="$ROOT/runs/eval_step_10" ;;
  TASK03_GRPO_UPDATE_20) RUN="$ROOT/runs/eval_step_20" ;;
  *) echo "condition is not in the frozen TASK03 eval allowlist" >&2; exit 92 ;;
esac
if [[ ! -f "$AUTH" ]]; then echo "TASK03 model-call authorization missing" >&2; exit 90; fi
"$PYTHON" - "$ROOT" "$AUTH" "$CONDITION" <<'PY'
import hashlib,json,subprocess,sys
from pathlib import Path
root=Path(sys.argv[1]); auth=json.loads(Path(sys.argv[2]).read_text(encoding="utf-8")); condition=sys.argv[3]
sha=lambda p: hashlib.sha256(p.read_bytes()).hexdigest()
assert auth.get("status")=="TASK03_MODEL_CALL_AUTHORIZED"
assert auth.get("github_reverse_verified") is True
assert auth.get("task03_manifest_sha256")==sha(root/"manifests/task03_premodel_manifest.json")
assert auth.get("prelaunch_attestation_sha256")==sha(root/"status/TASK03_PREMODEL_ATTESTATION.json")
g=subprocess.run(["nvidia-smi","--query-gpu=memory.used","--format=csv,noheader,nounits"],check=True,capture_output=True,text=True)
mem=[int(line.strip()) for line in g.stdout.splitlines() if line.strip()]
assert len(mem)==8 and all(value==0 for value in mem), f"GPUs not all idle: {{mem}}"
assert __import__("shutil").disk_usage("/mnt/data").free >= {DISK_GUARD_BYTES}, "disk guard failed"
completed_steps=()
run_paths={{
  "TASK03_BASE_RUNTIME_MATCHED": root/"runs/eval_base_reference",
  "TASK03_GRPO_UPDATE_5": root/"runs/eval_step_05",
  "TASK03_GRPO_UPDATE_10": root/"runs/eval_step_10",
  "TASK03_GRPO_UPDATE_20": root/"runs/eval_step_20",
}}
run=run_paths[condition]
if condition != "TASK03_BASE_RUNTIME_MATCHED":
    run=root/"runs/task03_grpo_seed17_fullft_20updates"
    assert (run/"status/exit_code").read_text().strip()=="0", "TASK03 training must exit successfully before checkpoint evaluation"
    events=[json.loads(line) for line in (run/"metrics/optimizer_steps.jsonl").read_text().splitlines() if line.strip()]
    successes=[int(e["global_step"]) for e in events if e.get("event")=="optimizer_step_success"]
    assert successes==list(range(1,21)), f"optimizer evidence sequence invalid: {{successes}}"
    expected=[5,10,20]
    account=[json.loads(line) for line in (run/"metrics/accounting.jsonl").read_text().splitlines() if line.strip()]
    saves=[int(e["protocol_update"]) for e in account if e.get("event")=="task03_checkpoint_export_pair_saved"]
    assert saves==expected, f"checkpoint/export schedule invalid: {{saves}}"
    completed_steps=tuple(saves)
    step=int(condition.rsplit("_",1)[-1])
    assert (run/f"exports/global_step_{{step}}/policy/config.json").is_file(), "planned HF export missing"
    assert (run/f"checkpoints/global_step_{{step}}/data.pt").is_file(), "planned resumable checkpoint missing"
slug=condition.lower()
preflight=root/"preflight"/f"{{slug}}_preflight.json"
assert preflight.is_file(), "condition-specific model-free evaluation preflight is missing"
assert not run_paths[condition].exists(), f"refusing existing eval output root: {{run_paths[condition]}}"
for name in (f"{{slug}}_attempted.json",f"{{slug}}_runner.log",f"{{slug}}_exit_code",f"{{slug}}_resource_preflight.json"):
    assert not (root/"status"/name).exists(), f"evaluation condition was already staged or attempted: {{name}}"
sys.path.insert(0,str(root/"runtime"))
from task03_optimizer_contract import DISK_GUARD_BYTES, projected_free_bytes
import os,shutil
free=shutil.disk_usage("/mnt/data").free
projected=projected_free_bytes(free,completed_steps)
assert projected>=DISK_GUARD_BYTES, f"TASK03 eval projected disk guard failed: free={{free}}, projected={{projected}}"
resource_path=root/"status"/f"{{slug}}_resource_preflight.json"
resource={{"event":"task03_eval_resource_preflight_pass","condition":condition,"free_bytes":free,"projected_free_bytes":projected,"reserved_remaining_bytes":free-projected,"disk_guard_bytes":DISK_GUARD_BYTES,"completed_checkpoint_steps":list(completed_steps),"gpu_memory_used_mib":mem}}
fd=os.open(resource_path,os.O_WRONLY|os.O_CREAT|os.O_EXCL,0o644)
with os.fdopen(fd,"w",encoding="utf-8") as f: json.dump(resource,f,sort_keys=True); f.write("\\n"); f.flush(); os.fsync(f.fileno())
dfd=os.open(str(resource_path.parent),os.O_RDONLY); os.fsync(dfd); os.close(dfd)
PY
SLUG=$(printf '%s' "$CONDITION" | tr '[:upper:]' '[:lower:]')
PREFLIGHT="$ROOT/preflight/${{SLUG}}_preflight.json"
if [[ ! -f "$PREFLIGHT" ]]; then echo "condition-specific model-free evaluation preflight is missing" >&2; exit 93; fi
if [[ -e "$RUN" ]]; then echo "refusing existing eval output root: $RUN" >&2; exit 94; fi
ATTEMPT="$ROOT/status/${{SLUG}}_attempted.json"
LOG="$ROOT/status/${{SLUG}}_runner.log"
EXIT="$ROOT/status/${{SLUG}}_exit_code"
if [[ -e "$ATTEMPT" || -e "$LOG" || -e "$EXIT" ]]; then echo "evaluation condition already attempted; no retry" >&2; exit 95; fi
"$PYTHON" - "$ATTEMPT" "$CONDITION" "$AUTH" <<'PY'
import hashlib,json,os,sys
from datetime import datetime,timezone
path,condition,auth_path=sys.argv[1:]
d={{"event":"task03_eval_attempt_started","condition":condition,"utc":datetime.now(timezone.utc).isoformat(),"authorization_sha256":hashlib.sha256(open(auth_path,"rb").read()).hexdigest(),"model_calls_at_start":0,"optimizer_updates":0,"critic_calls":0,"teacher_forwards":0}}
fd=os.open(path,os.O_WRONLY|os.O_CREAT|os.O_EXCL,0o644)
with os.fdopen(fd,"w",encoding="utf-8") as f: json.dump(d,f,sort_keys=True); f.write("\\n"); f.flush(); os.fsync(f.fileno())
dfd=os.open(os.path.dirname(path),os.O_RDONLY); os.fsync(dfd); os.close(dfd)
PY
python3 - "$LOG" <<'PY'
import os,sys
fd=os.open(sys.argv[1],os.O_WRONLY|os.O_CREAT|os.O_EXCL,0o644); os.fsync(fd); os.close(fd)
PY
export PYTHONPATH="$ROOT/runtime:$ROOT/runtime/terminal_overlay:{BASE}/execution_20260926_982f06d/row_alignment_recovery_143_v1/skyrl-train:{BASE}/execution_20260926_982f06d/repo/scripts:{RECOVERY}/runtime_overlay_main9bf2198/scripts:{RECOVERY}/model_free_runtime_qualification_attempt2/repo/src:/mnt/data/ywj/rlsd_terminal_runtime08/tmp/skyrl-upstream/skyrl-train:/mnt/data/ywj/rlsd_terminal_runtime08/tmp/skyrl-upstream/skyrl-gym"
export PYTORCH_CUDA_ALLOC_CONF=expandable_segments:True
export PYTHONUNBUFFERED=1
set +e
"$PYTHON" "$EVALUATOR" --run-eval --condition "$CONDITION" > "$LOG" 2>&1
RC=$?
set -e
printf '%s\\n' "$RC" > "$EXIT.tmp"
mv "$EXIT.tmp" "$EXIT"
exit "$RC"
'''.encode("utf-8")


def _config_for_task03(config: dict[str, Any], parquet_path: Path) -> dict[str, Any]:
    cfg = copy.deepcopy(config)
    trainer = cfg["trainer"]
    trainer["ckpt_path"] = str(TASK03_RUN / "checkpoints")
    trainer["export_path"] = str(TASK03_RUN / "exports")
    trainer["project_name"] = "formal_v23_weekly_task03_grpo_length_curve"
    trainer["run_name"] = "task03_grpo_seed17_fullft_20updates"
    trainer["resume_mode"] = "none"
    trainer["resume_path"] = None
    trainer["eval_before_train"] = False
    trainer["eval_interval"] = -1
    trainer["ckpt_interval"] = -1
    trainer["hf_save_interval"] = -1
    trainer["max_ckpts_to_keep"] = 3
    trainer["turn_credit"]["condition"] = "grpo"
    trainer["turn_credit"]["accounting_path"] = str(TASK03_RUN / "metrics/accounting.jsonl")
    trainer["turn_credit"]["provenance_path"] = str(TASK03_RUN / "metrics/provenance.jsonl")
    trainer["turn_credit"]["optimizer_event_path"] = str(TASK03_RUN / "metrics/optimizer_steps.jsonl")
    trainer["turn_credit"]["checkpoint_steps"] = list(MILESTONE_STEPS)
    trainer["turn_credit"]["save_final_export"] = False
    trainer["terminal_rlsd"]["enabled"] = False
    trainer["terminal_rlsd"]["evidence_dir"] = str(TASK03_RUN / "metrics/terminal_rlsd_evidence")
    cfg["data"]["train_data"] = [str(parquet_path)]
    cfg["data"]["val_data"] = []
    actual_diff = _deep_diff(json.loads(TASK02_CONFIG_PATH.read_text(encoding="utf-8")), cfg)
    if actual_diff != EXPECTED_CONFIG_DIFFS:
        raise RuntimeError(f"TASK03 config has non-whitelisted diff paths: {sorted(actual_diff ^ EXPECTED_CONFIG_DIFFS)}; actual={sorted(actual_diff)}")
    return cfg


def _task03_eval_contract(eval_manifest: dict[str, Any]) -> dict[str, Any]:
    evaluation = eval_manifest["evaluation"]
    return {
        "schema_version": "formal_v23_task03_eval_contract_v1",
        "source_manifest_sha256": EVAL_MANIFEST_SHA256,
        "scope": evaluation["scope"],
        "task_count": evaluation["task_count"],
        "rollouts_per_task": evaluation["rollouts_per_task"],
        "trajectory_count_per_checkpoint": evaluation["trajectory_count"],
        "slots": evaluation["slots"],
        "seed_formula": evaluation["seed_formula"],
        "horizon_turns": evaluation["horizon_turns"],
        "max_input_tokens": evaluation["max_input_tokens"],
        "max_generate_tokens_per_turn": evaluation["max_generate_tokens_per_turn"],
        "generation_sampling": evaluation["generation_sampling"],
        "environment": evaluation["environment"],
        "model": eval_manifest["model"],
        "runtime_python": str(PYTHON),
        "runtime_python_version": "3.12.14",
        "optimizer_updates": 0,
        "critic_calls": 0,
        "teacher_forwards": 0,
        "guideline_sidecar_to_student": False,
        "planned_conditions": [
            {"condition": "TASK03_BASE_RUNTIME_MATCHED", "model": str(MODEL_PATH), "run_dir": str(TASK03_ROOT / "runs/eval_base_reference")},
            *[
                {"condition": f"TASK03_GRPO_UPDATE_{step}", "model": str(TASK03_RUN / f"exports/global_step_{step}/policy"), "run_dir": str(TASK03_ROOT / f"runs/eval_step_{step:02d}")}
                for step in MILESTONE_STEPS
            ],
        ],
    }


def _collect_old_request_seeds() -> tuple[set[int], list[str]]:
    seeds: set[int] = set()
    files = []
    for path in sorted((N20_ROOT / "runs").rglob("accounting.jsonl")):
        files.append(str(path))
        with path.open(encoding="utf-8", errors="replace") as stream:
            for line in stream:
                try:
                    event = json.loads(line)
                except json.JSONDecodeError:
                    continue
                if isinstance(event, dict) and event.get("request_seed") is not None:
                    seeds.add(int(event["request_seed"]))
    return seeds, files


def build() -> dict[str, Any]:
    import pyarrow as pa
    import pyarrow.parquet as pq

    if TASK03_ROOT.exists():
        raise RuntimeError(f"refusing pre-existing TASK03 output root: {TASK03_ROOT}")
    input_evidence = _validate_external_inputs()
    n20_manifest = json.loads(N20_MANIFEST_PATH.read_text(encoding="utf-8"))
    task_ids = [str(task["task_id"]) for task in n20_manifest["tasks"]]
    source_table = pq.read_table(N20_PARQUET_PATH)
    source_rows = source_table.to_pylist()
    presentations, seed_rows, batch_map = _make_seed_schedule(task_ids)
    old_actual, old_theoretical, accounting_file_count = _historical_seeds(task_ids)
    actual_old_request_seeds, accounting_files = _collect_old_request_seeds()
    eval_manifest = json.loads(EVAL_MANIFEST_PATH.read_text(encoding="utf-8"))
    eval_seeds = _validate_eval_seed_grid(eval_manifest["entries"])
    new_seed_values = {int(row["request_seed"]) for row in seed_rows}
    collisions = {
        "actual_historical_training_requests": sorted(new_seed_values & (old_actual | actual_old_request_seeds)),
        "theoretical_historical_namespaces": sorted(new_seed_values & old_theoretical),
        "task02_profile_seed_map": sorted(new_seed_values & set(map(int, json.loads(TASK02_SEED_MAP_PATH.read_text(encoding="utf-8"))["seeds"]))),
        "frozen_eval_seeds": sorted(new_seed_values & eval_seeds),
    }
    if any(collisions.values()):
        raise RuntimeError(f"TASK03 rollout seed collision detected: {collisions}")
    ordered_task03_rows = _prepare_training_rows(source_rows, presentations, task_ids)
    task03_rows = ordered_task03_rows
    emitted_rows = task03_rows
    for update_index in range(20):
        batch = emitted_rows[update_index * 4 : update_index * 4 + 4]
        expected_tasks = batch_map[update_index + 1]
        expected_namespace = ROLL_OUT_NAMESPACES[update_index]
        if [str(row["extra_info"]["task_id"]) for row in batch] != expected_tasks:
            raise RuntimeError(f"effective dataloader batch {update_index + 1} differs from frozen task order")
        if any(int(row["extra_info"]["schedule_update"]) != expected_namespace for row in batch):
            raise RuntimeError(f"effective dataloader batch {update_index + 1} mixes schedule namespaces")
    parquet = pa.Table.from_pylist(task03_rows, schema=source_table.schema)
    if parquet.num_rows != 80 or parquet.schema != source_table.schema:
        raise RuntimeError("TASK03 Parquet failed 80-row/schema preflight")

    # Validate every config/source transformation before creating the output
    # root. A model-free contract failure must not leave a partial TASK03 tree.
    training_path = TASK03_ROOT / "data/task03_train_seed17_schedule20001_20020.parquet"
    task02_cfg = json.loads(TASK02_CONFIG_PATH.read_text(encoding="utf-8"))
    resolved_cfg = _config_for_task03(task02_cfg, training_path)
    eval_manifest_bytes = EVAL_MANIFEST_PATH.read_bytes()
    eval_contract = _task03_eval_contract(eval_manifest)
    original_train_script = TASK02_TRAIN_SCRIPT_PATH.read_bytes()
    patched_train_script = _patched_train_script(original_train_script)
    original_eval_script = N20_EVALUATOR_PATH.read_bytes()
    patched_eval_script = _patched_eval_script(original_eval_script)
    runtime_preflight_source = Path(__file__).with_name("task03_runtime_preflight.py").read_bytes()
    import ast
    ast.parse(runtime_preflight_source.decode("utf-8", errors="strict"))
    contract_module = Path(__file__).with_name("task03_optimizer_contract.py").read_bytes()
    if sha_bytes(contract_module) != sha_file(Path(__file__).with_name("task03_optimizer_contract.py")):
        raise RuntimeError("TASK03 optimizer contract file changed during build")
    adapter_bytes = TASK02_ADAPTER_PATH.read_bytes()

    # No TASK03 root is created until all source, model, runtime, task, seed,
    # schedule, disk, and GPU preflights above have passed.
    TASK03_ROOT.mkdir(parents=True, exist_ok=False)
    for rel in (
        "configs", "data", "manifests", "runtime", "runner", "status", "runs",
        "runtime/relay_logs", "runs/task03_grpo_seed17_fullft_20updates",
        "runs/task03_grpo_seed17_fullft_20updates/checkpoints",
        "runs/task03_grpo_seed17_fullft_20updates/exports",
        "runs/task03_grpo_seed17_fullft_20updates/metrics", "preflight",
    ):
        (TASK03_ROOT / rel).mkdir(parents=True, exist_ok=True)

    pq.write_table(parquet, training_path, compression="snappy")
    with training_path.open("rb") as stream:
        os.fsync(stream.fileno())
    reread = pq.read_table(training_path)
    reread_rows = reread.to_pylist()
    if reread.num_rows != 80:
        raise RuntimeError("written TASK03 Parquet failed row-count round-trip")
    reread_emitted_rows = reread_rows
    for update_index in range(20):
        batch = reread_emitted_rows[update_index * 4 : update_index * 4 + 4]
        if [str(row["extra_info"]["task_id"]) for row in batch] != batch_map[update_index + 1]:
            raise RuntimeError(f"round-tripped effective loader batch {update_index + 1} differs from frozen order")
        if any(int(row["extra_info"]["schedule_update"]) != ROLL_OUT_NAMESPACES[update_index] for row in batch):
            raise RuntimeError(f"round-tripped effective loader batch {update_index + 1} mixes namespaces")
    if [canonical_bytes(reread_rows[index]["prompt"]) for index in range(80)] != [canonical_bytes(row["prompt"]) for row in task03_rows]:
        raise RuntimeError("TASK03 student prompts changed during Parquet round-trip")

    artifacts: dict[str, bytes] = {
        "configs/task03_resolved.json": (json.dumps(resolved_cfg, sort_keys=True, indent=2, ensure_ascii=False) + "\n").encode("utf-8"),
        "configs/task03_eval_contract.json": (json.dumps(eval_contract, sort_keys=True, indent=2, ensure_ascii=False) + "\n").encode("utf-8"),
        "manifests/task03_eval_manifest.json": eval_manifest_bytes,
        "manifests/task03_training_schedule.json": (json.dumps({
            "schema_version": "formal_v23_task03_training_schedule_v1",
            "status": "STAGED_PENDING_GITHUB_REVERSE_VERIFICATION",
            "source_n20_manifest_sha256": N20_MANIFEST_SHA256,
            "source_training_parquet_sha256": N20_TRAIN_PARQUET_SHA256,
            "trainer_seed": 17,
            "task_order": task_ids,
            "protocol_updates": 20,
            "task_presentations": presentations,
            "dataloader": {
                "implementation": "TASK02 TurnCreditTrainerMixin.build_dataloader",
                "trainer_seed": 17,
                "batch_size": 4,
                "shuffle": False,
                "num_workers": 0,
                "drop_last": True,
                "epochs": 1,
                "sampler_emitted_dataset_indices": list(range(80)),
                "stored_row_order": [
                    {
                        "stored_row_index": index,
                        "task_id": row["extra_info"]["task_id"],
                        "schedule_update_namespace": row["extra_info"]["schedule_update"],
                    }
                    for index, row in enumerate(task03_rows)
                ],
                "emitted_protocol_update_order": list(range(1, 21)),
            },
            "batches": [{"protocol_update": step, "schedule_update_namespace": ROLL_OUT_NAMESPACES[step - 1], "task_ids": batch_map[step], "tasks_per_update": 4, "rollouts_per_task": 4, "trajectory_count": 16} for step in range(1, 21)],
            "total_task_presentations": 80,
            "total_canonical_training_trajectories": 320,
            "checkpoint_export_steps": list(MILESTONE_STEPS),
        }, sort_keys=True, indent=2, ensure_ascii=False) + "\n").encode("utf-8"),
        "manifests/task03_rollout_seed_map.json": (json.dumps({
            "schema_version": "formal_v23_task03_rollout_seed_map_v1",
            "seed_formula": ROLLOUT_SEED_FORMULA,
            "trainer_seed": 17,
            "entries": seed_rows,
            "entry_count": len(seed_rows),
            "unique_seed_count": len(new_seed_values),
            "collision_audit": {"status": "PASS", "counts": {key: 0 for key in collisions}, "historical_accounting_files": accounting_file_count, "historical_accounting_paths": accounting_files, "historical_actual_request_seed_count": len(actual_old_request_seeds), "task02_seed_map_count": 128, "historical_namespace_count": len(old_theoretical)},
        }, sort_keys=True, indent=2, ensure_ascii=False) + "\n").encode("utf-8"),
        "runtime/turn_credit_pilot_train.py": patched_train_script,
        "runtime/task03_eval.py": patched_eval_script,
        "runtime/task03_optimizer_contract.py": contract_module,
        "runtime/n20_termigen_adapter.py": adapter_bytes,
        "runtime/formal_v22_stage0a_action_format.py": ACTION_FORMAT_PATH.read_bytes(),
        "runner/runtime_preflight.py": runtime_preflight_source,
    }
    for name, item in sorted(json.loads(TASK02_MANIFEST_PATH.read_text(encoding="utf-8"))["input_evidence"]["effective_skyrl_runtime"].items()):
        source = Path(item["path"])
        artifacts[f"runtime/skyrl_effective/{name}"] = source.read_bytes()
    for name in sorted(TERMINAL_OVERLAY_SHAS):
        artifacts[f"runtime/terminal_overlay/terminal_rlsd/{name}"] = (TERMINAL_OVERLAY_ROOT / name).read_bytes()
    for rel, payload in artifacts.items():
        write_new(TASK03_ROOT / rel, payload)
    for rank_file in sorted(artifacts):
        if rank_file.startswith("runtime/skyrl_effective/"):
            target = TASK03_ROOT / rank_file
            expected = json.loads(TASK02_MANIFEST_PATH.read_text(encoding="utf-8"))["input_evidence"]["effective_skyrl_runtime"][Path(rank_file).name]["sha256"]
            if sha_file(target) != expected:
                raise RuntimeError(f"staged effective runtime SHA mismatch: {target}")
    # The full adapter/generator source files are frozen copies; neither is modified.
    if sha_file(TASK03_ROOT / "runtime/n20_termigen_adapter.py") != TASK02_ADAPTER_SHA256:
        raise RuntimeError("staged environment adapter SHA mismatch")
    if sha_file(TASK03_ROOT / "runtime/formal_v22_stage0a_action_format.py") != ACTION_FORMAT_SHA256:
        raise RuntimeError("staged action-format tokenizer module SHA mismatch")
    for name, expected in TERMINAL_OVERLAY_SHAS.items():
        target = TASK03_ROOT / "runtime/terminal_overlay/terminal_rlsd" / name
        if sha_file(target) != expected:
            raise RuntimeError(f"staged terminal_rlsd module SHA mismatch: {target}")

    # Immutable, foreground-only launcher. It is intentionally not executed by
    # build/verify and hard-requires a separately committed authorization file.
    launcher = f'''#!/usr/bin/env bash
set -euo pipefail
ROOT="{TASK03_ROOT}"
RUN="{TASK03_RUN}"
AUTH="$ROOT/status/TASK03_MODEL_CALL_AUTHORIZED.json"
PYTHON="{PYTHON}"
CONFIG="$ROOT/configs/task03_resolved.json"
TRAINER="$ROOT/runtime/turn_credit_pilot_train.py"
if [[ ! -f "$AUTH" ]]; then
  echo "TASK03_MODEL_CALL_AUTHORIZED status file missing; refusing model call" >&2
  exit 90
fi
"$PYTHON" - "$AUTH" <<'PY'
import hashlib,json,sys
d=json.load(open(sys.argv[1],encoding="utf-8"))
root=__import__("pathlib").Path(sys.argv[1]).parent.parent
sha=lambda p: hashlib.sha256(p.read_bytes()).hexdigest()
assert d.get("status") == "TASK03_MODEL_CALL_AUTHORIZED"
assert d.get("github_reverse_verified") is True
assert d.get("task03_manifest_sha256") == sha(root/"manifests/task03_premodel_manifest.json")
assert d.get("prelaunch_attestation_sha256") == sha(root/"status/TASK03_PREMODEL_ATTESTATION.json")
PY
BASE_SUM="$ROOT/runs/eval_base_reference/summary.json"
if [[ ! -f "$BASE_SUM" ]]; then echo "runtime-matched BASE endpoint must complete before TASK03 training" >&2; exit 96; fi
"$PYTHON" - "$BASE_SUM" <<'PY'
import json,sys
d=json.load(open(sys.argv[1],encoding="utf-8"))
assert d.get("status") == "TASK03_BASE_RUNTIME_MATCHED_EVAL_COMPLETE"
assert d.get("completed_trajectories") == 40 and d.get("target_trajectories") == 40
assert d.get("optimizer_updates") == 0 and d.get("critic_calls") == 0 and d.get("teacher_forwards") == 0
assert d.get("blind_evaluation_trajectories") == 0 and d.get("formal_evaluation_trajectories") == 0
PY
"$PYTHON" - "$ROOT" <<'PY'
import json,os,shutil,subprocess,sys
from datetime import datetime,timezone
from pathlib import Path
root=Path(sys.argv[1])
sys.path.insert(0,str(root/"runtime"))
from task03_optimizer_contract import DISK_GUARD_BYTES,projected_free_bytes
run=root/"runs/task03_grpo_seed17_fullft_20updates"
for path in (run/"status/start_time",run/"status/exit_code",run/"runner.log"):
    assert not path.exists(), f"refusing existing TASK03 run artifact: {{path}}"
resource_path=root/"status/TASK03_TRAIN_START_RESOURCE_PREFLIGHT.json"
assert not resource_path.exists(), "TASK03 training start resource preflight already exists"
free=shutil.disk_usage("/mnt/data").free
projected=projected_free_bytes(free,())
assert projected>=DISK_GUARD_BYTES, f"TASK03 training projected disk guard failed: free={{free}}, projected={{projected}}"
gpu=subprocess.run(["nvidia-smi","--query-gpu=index,name,memory.used","--format=csv,noheader,nounits"],check=True,capture_output=True,text=True)
gpu_rows=[]
for line in gpu.stdout.strip().splitlines():
    index,name,memory=[part.strip() for part in line.split(",")]
    gpu_rows.append({{"index":int(index),"name":name,"memory_used_mib":int(memory)}})
assert len(gpu_rows)==8 and all(row["name"]=="NVIDIA GeForce RTX 4090" and row["memory_used_mib"]==0 for row in gpu_rows), f"GPU start gate failed: {{gpu_rows}}"
record={{"event":"task03_train_start_resource_preflight_pass","utc":datetime.now(timezone.utc).isoformat(),"host":__import__("socket").gethostname(),"free_bytes":free,"projected_free_bytes":projected,"reserved_remaining_bytes":free-projected,"disk_guard_bytes":DISK_GUARD_BYTES,"completed_checkpoint_steps":[],"gpus":gpu_rows,"model_calls":0,"optimizer_updates":0,"critic_calls":0,"teacher_forwards":0}}
fd=os.open(resource_path,os.O_WRONLY|os.O_CREAT|os.O_EXCL,0o644)
with os.fdopen(fd,"w",encoding="utf-8") as f: json.dump(record,f,sort_keys=True); f.write("\\n"); f.flush(); os.fsync(f.fileno())
dfd=os.open(str(resource_path.parent),os.O_RDONLY); os.fsync(dfd); os.close(dfd)
PY
for path in "$RUN/status/start_time" "$RUN/status/exit_code" "$RUN/runner.log"; do
  if [[ -e "$path" ]]; then echo "refusing existing run artifact: $path" >&2; exit 91; fi
done
mkdir -p "$RUN/status" "$RUN/metrics" "$RUN/checkpoints" "$RUN/exports"
export PYTHONPATH="$ROOT/runtime:$ROOT/runtime/terminal_overlay:{BASE}/execution_20260926_982f06d/row_alignment_recovery_143_v1/skyrl-train:{BASE}/execution_20260926_982f06d/repo/scripts:{RECOVERY}/runtime_overlay_main9bf2198/scripts:{RECOVERY}/model_free_runtime_qualification_attempt2/repo/src:/mnt/data/ywj/rlsd_terminal_runtime08/tmp/skyrl-upstream/skyrl-train:/mnt/data/ywj/rlsd_terminal_runtime08/tmp/skyrl-upstream/skyrl-gym"
export PYTORCH_CUDA_ALLOC_CONF=expandable_segments:True
export PYTHONUNBUFFERED=1
cd "$ROOT"
date -u +%FT%TZ > "$RUN/status/start_time"
nvidia-smi --query-gpu=index,timestamp,memory.used,utilization.gpu,power.draw --format=csv,noheader,nounits -l 5 > "$RUN/gpu_telemetry.csv" 2> "$RUN/gpu_telemetry.stderr" &
GPU_SAMPLER_PID=$!
cleanup() {{ kill "$GPU_SAMPLER_PID" 2>/dev/null || true; wait "$GPU_SAMPLER_PID" 2>/dev/null || true; }}
trap cleanup EXIT
set +e
"$PYTHON" "$TRAINER" --resolved-config "$CONFIG" > "$RUN/runner.log" 2>&1
RUN_RC=$?
set -e
printf '%s\\n' "$RUN_RC" > "$RUN/status/exit_code.tmp"
mv "$RUN/status/exit_code.tmp" "$RUN/status/exit_code"
date -u +%FT%TZ > "$RUN/status/end_time"
exit "$RUN_RC"
'''.encode("utf-8")
    artifacts["runner/launch_task03.sh"] = launcher
    write_new(TASK03_ROOT / "runner/launch_task03.sh", launcher)
    os.chmod(TASK03_ROOT / "runner/launch_task03.sh", 0o750)

    eval_launcher = _task03_eval_launcher()
    artifacts["runner/run_eval_task03.sh"] = eval_launcher
    write_new(TASK03_ROOT / "runner/run_eval_task03.sh", eval_launcher)
    os.chmod(TASK03_ROOT / "runner/run_eval_task03.sh", 0o750)

    # Capture exact input identity and generated artifact hashes. The manifest
    # avoids self-reference; SHA256SUMS covers every file after it is written.
    task03_manifest = {
        "schema_version": "formal_v23_task03_premodel_manifest_v1",
        "status": "STAGED_PENDING_GITHUB_REVERSE_VERIFICATION",
        "experiment_id": "FORMAL_V23_WEEKLY_TASK03_GRPO_LENGTH_CURVE_20260928",
        "repository": REPOSITORY,
        "protocol_base_main_sha": PROTOCOL_BASE_MAIN_SHA,
        "protocol": "docs/159_TASK03_GRPO_LENGTH_CURVE_PROTOCOL.md",
        "protocol_commit": "7dea48dbfc51309c00e0d00dc90190303bf57c94",
        "preparation_tooling": {
            "repository_paths": TASK03_TOOL_PATHS,
            "sha256": {
                "builder": sha_file(Path(__file__)),
                "optimizer_contract": sha_file(Path(__file__).with_name("task03_optimizer_contract.py")),
                "runtime_preflight": sha_file(Path(__file__).with_name("task03_runtime_preflight.py")),
                "unit_tests": sha_file(Path(__file__).with_name("test_task03_optimizer_contract.py")),
                "premodel_seal": sha_file(Path(__file__).with_name("seal_task03_premodel.py")),
            },
        },
        "source_inputs": input_evidence,
        "frozen_regime": {
            "method": "GRPO",
            "model_path": str(MODEL_PATH),
            "trainer_seed": 17,
            "resume_mode": "none",
            "updates": 20,
            "tasks_per_update": 4,
            "rollouts_per_task": 4,
            "horizon_turns": 8,
            "training_trajectories": 320,
            "rollout_schedule_namespaces": list(ROLL_OUT_NAMESPACES),
            "rollout_seed_formula": ROLLOUT_SEED_FORMULA,
            "task_order_repeated_cycles": 4,
            "optimizer_checkpoint_export_steps": list(MILESTONE_STEPS),
            "learning_rate": 1e-6,
            "adam_betas": [0.9, 0.999],
            "weight_decay": 0.01,
            "max_grad_norm": 1.0,
            "warmup_steps": 0,
            "update_epochs_per_batch": 1,
            "policy_sequence_parallel_size": 2,
            "vllm_tensor_parallel_size": 4,
            "critic_calls": 0,
            "teacher_forwards": 0,
            "lora": "NO_GO_NATIVE_PATH",
        },
        "effective_runtime_import_plan": {
            "pythonpath_order": [
                str(TASK03_ROOT / "runtime"),
                str(TASK03_ROOT / "runtime/terminal_overlay"),
                "/mnt/data/ywj/formal_v23_monday_n36_pilot_20260926/execution_20260926_982f06d/row_alignment_recovery_143_v1/skyrl-train",
                "/mnt/data/ywj/formal_v23_monday_n36_pilot_20260926/execution_20260926_982f06d/repo/scripts",
                str(RECOVERY / "runtime_overlay_main9bf2198/scripts"),
                str(RECOVERY / "model_free_runtime_qualification_attempt2/repo/src"),
                "/mnt/data/ywj/rlsd_terminal_runtime08/tmp/skyrl-upstream/skyrl-train",
                "/mnt/data/ywj/rlsd_terminal_runtime08/tmp/skyrl-upstream/skyrl-gym",
            ],
            "terminal_rlsd_overlay": input_evidence["effective_terminal_rlsd_overlay"],
            "action_format_module_sha256": ACTION_FORMAT_SHA256,
            "task02_skyrl_runtime_files": input_evidence["effective_skyrl_runtime"],
        },
        "artifacts": {
            "training_parquet": {"path": str(training_path), "bytes": training_path.stat().st_size, "sha256": sha_file(training_path), "rows": 80},
            "eval_manifest": {"path": str(TASK03_ROOT / "manifests/task03_eval_manifest.json"), "bytes": len(eval_manifest_bytes), "sha256": sha_bytes(eval_manifest_bytes), "keys": 40},
            "files": {},
        },
        "output_plan": {
            "run_root": str(TASK03_RUN),
            "planned_checkpoints_and_exports": list(MILESTONE_STEPS),
            "task03_eval_trajectories": 160,
            "task03_total_planned_gpu_trajectories": 480,
            "planned_gpu_wall_hours_upper_bound": 7,
            "task04_worst_case_additional_wall_hours": 11,
            "combined_mainline_wall_hours_with_task02_upper_bound": 18.3,
            "weekly_gpu_wall_cap_hours": 120,
            "disk_guard_bytes": DISK_GUARD_BYTES,
        },
        "counters_at_build": {
            "model_calls": 0,
            "target_model_reward_rollouts": 0,
            "optimizer_updates": 0,
            "critic_calls": 0,
            "teacher_forwards": 0,
            "blind_evaluation_trajectories": 0,
            "formal_evaluation_trajectories": 0,
            "task03_runner_started": False,
        },
    }
    for rel in sorted(artifacts):
        target = TASK03_ROOT / rel
        task03_manifest["artifacts"]["files"][rel] = {"bytes": target.stat().st_size, "sha256": sha_file(target)}
    manifest_bytes = (json.dumps(task03_manifest, sort_keys=True, indent=2, ensure_ascii=False) + "\n").encode("utf-8")
    write_new(TASK03_ROOT / "manifests/task03_premodel_manifest.json", manifest_bytes)
    sums = []
    for path in sorted(item for item in TASK03_ROOT.rglob("*") if item.is_file() and item.name != "SHA256SUMS"):
        sums.append(f"{sha_file(path)}  {path.relative_to(TASK03_ROOT).as_posix()}")
    write_new(TASK03_ROOT / "SHA256SUMS", ("\n".join(sums) + "\n").encode("utf-8"))
    return {
        "status": task03_manifest["status"],
        "root": str(TASK03_ROOT),
        "manifest_sha256": sha_file(TASK03_ROOT / "manifests/task03_premodel_manifest.json"),
        "parquet_sha256": sha_file(training_path),
        "parquet_bytes": training_path.stat().st_size,
        "schedule_rows": len(presentations),
        "seed_rows": len(seed_rows),
        "seed_collisions": collisions,
        "artifact_file_count": len(sums),
        "current_disk_free_bytes": input_evidence["preparation_snapshot"]["free_disk_bytes"],
        "gpus": input_evidence["preparation_snapshot"]["gpus"],
        "model_calls": 0,
        "target_model_reward_rollouts": 0,
        "optimizer_updates": 0,
        "critic_calls": 0,
        "teacher_forwards": 0,
        "blind_evaluation_trajectories": 0,
        "formal_evaluation_trajectories": 0,
        "task03_runner_started": False,
    }


def verify_only() -> dict[str, Any]:
    import pyarrow.parquet as pq

    if not TASK03_ROOT.is_dir():
        raise RuntimeError(f"TASK03 root missing: {TASK03_ROOT}")
    manifest_path = TASK03_ROOT / "manifests/task03_premodel_manifest.json"
    if not manifest_path.is_file():
        raise RuntimeError("TASK03 premodel manifest missing")
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    if manifest.get("status") != "STAGED_PENDING_GITHUB_REVERSE_VERIFICATION":
        raise RuntimeError("TASK03 package status unexpected")
    if manifest.get("protocol_base_main_sha") != PROTOCOL_BASE_MAIN_SHA:
        raise RuntimeError("TASK03 package was built against an unexpected main commit")
    tooling = manifest.get("preparation_tooling", {})
    if tooling.get("repository_paths") != TASK03_TOOL_PATHS:
        raise RuntimeError("TASK03 preparation tooling repository path map changed")
    local_tool_paths = {
        "builder": Path(__file__),
        "optimizer_contract": Path(__file__).with_name("task03_optimizer_contract.py"),
        "runtime_preflight": Path(__file__).with_name("task03_runtime_preflight.py"),
        "unit_tests": Path(__file__).with_name("test_task03_optimizer_contract.py"),
        "premodel_seal": Path(__file__).with_name("seal_task03_premodel.py"),
    }
    expected_tool_hashes = {name: sha_file(path) for name, path in local_tool_paths.items()}
    if tooling.get("sha256") != expected_tool_hashes:
        raise RuntimeError("TASK03 preparation tooling source hashes differ from the committed tool set")
    current_inputs = _validate_external_inputs()
    expected_inputs = copy.deepcopy(manifest["source_inputs"])
    observed_inputs = copy.deepcopy(current_inputs)
    # Only the live point-in-time resource snapshot is expected to change. All
    # frozen content/runtime identities are compared again on every verify.
    expected_inputs.pop("preparation_snapshot", None)
    observed_inputs.pop("preparation_snapshot", None)
    if canonical_bytes(expected_inputs) != canonical_bytes(observed_inputs):
        raise RuntimeError("TASK03 frozen source/runtime identity differs from the pre-model manifest")

    task02_manifest = json.loads(TASK02_MANIFEST_PATH.read_text(encoding="utf-8"))
    task02_config = json.loads(TASK02_CONFIG_PATH.read_text(encoding="utf-8"))
    expected_config = _config_for_task03(task02_config, TASK03_ROOT / "data/task03_train_seed17_schedule20001_20020.parquet")
    observed_config = json.loads((TASK03_ROOT / "configs/task03_resolved.json").read_text(encoding="utf-8"))
    if canonical_bytes(expected_config) != canonical_bytes(observed_config):
        raise RuntimeError("TASK03 resolved config no longer matches the exact whitelisted TASK02-derived diff")
    eval_manifest = json.loads((TASK03_ROOT / "manifests/task03_eval_manifest.json").read_text(encoding="utf-8"))
    if canonical_bytes(eval_manifest) != canonical_bytes(json.loads(EVAL_MANIFEST_PATH.read_text(encoding="utf-8"))):
        raise RuntimeError("TASK03 copied endpoint evaluation manifest differs from the frozen N20 manifest")
    if canonical_bytes(_task03_eval_contract(eval_manifest)) != canonical_bytes(json.loads((TASK03_ROOT / "configs/task03_eval_contract.json").read_text(encoding="utf-8"))):
        raise RuntimeError("TASK03 unified evaluation contract differs from the frozen source contract")

    n20_manifest = json.loads(N20_MANIFEST_PATH.read_text(encoding="utf-8"))
    task_ids = [str(task["task_id"]) for task in n20_manifest["tasks"]]
    expected_presentations, expected_seed_rows, expected_batch_map = _make_seed_schedule(task_ids)
    seed_map = json.loads((TASK03_ROOT / "manifests/task03_rollout_seed_map.json").read_text(encoding="utf-8"))
    if canonical_bytes(seed_map.get("entries")) != canonical_bytes(expected_seed_rows):
        raise RuntimeError("TASK03 rollout seed map differs from the exact frozen schedule/formula")
    old_actual, old_theoretical, accounting_file_count = _historical_seeds(task_ids)
    new_seeds = {int(row["request_seed"]) for row in expected_seed_rows}
    if new_seeds & (old_actual | old_theoretical):
        raise RuntimeError("TASK03 rollout seed collision appeared since package construction")
    collision_audit = seed_map.get("collision_audit", {})
    if collision_audit.get("status") != "PASS" or collision_audit.get("counts") != {
        "actual_historical_training_requests": 0,
        "theoretical_historical_namespaces": 0,
        "task02_profile_seed_map": 0,
        "frozen_eval_seeds": 0,
    }:
        raise RuntimeError("TASK03 frozen collision audit record is incomplete or nonzero")
    if int(seed_map.get("entry_count", -1)) != 2560 or int(seed_map.get("unique_seed_count", -1)) != 2560:
        raise RuntimeError("TASK03 seed map does not contain exactly 2,560 unique generation request keys")

    schedule = json.loads((TASK03_ROOT / "manifests/task03_training_schedule.json").read_text(encoding="utf-8"))
    dataloader = schedule.get("dataloader", {})
    expected_dataloader = _task02_dataloader_contract(TASK02_TRAIN_SCRIPT_PATH.read_bytes())
    expected_batches = [
        {
            "protocol_update": step,
            "schedule_update_namespace": ROLL_OUT_NAMESPACES[step - 1],
            "task_ids": expected_batch_map[step],
            "tasks_per_update": 4,
            "rollouts_per_task": 4,
            "trajectory_count": 16,
        }
        for step in range(1, 21)
    ]
    if schedule.get("task_order") != task_ids or schedule.get("protocol_updates") != 20:
        raise RuntimeError("TASK03 training schedule task identity/order or update count changed")
    if canonical_bytes(schedule.get("task_presentations")) != canonical_bytes(expected_presentations):
        raise RuntimeError("TASK03 task presentation schedule differs from the frozen 20×4 order")
    if canonical_bytes(schedule.get("batches")) != canonical_bytes(expected_batches):
        raise RuntimeError("TASK03 emitted batch manifest differs from the independently reconstructed schedule")
    if dataloader.get("sampler_emitted_dataset_indices") != list(range(80)):
        raise RuntimeError("TASK03 schedule assumes a non-frozen row permutation")
    if canonical_bytes(dataloader) != canonical_bytes({
        "implementation": expected_dataloader["implementation"],
        "trainer_seed": 17,
        "batch_size": 4,
        "shuffle": False,
        "num_workers": 0,
        "drop_last": True,
        "epochs": 1,
        "sampler_emitted_dataset_indices": list(range(80)),
        "stored_row_order": [
            {
                "stored_row_index": index,
                "task_id": presentation["task_id"],
                "schedule_update_namespace": presentation["schedule_update_namespace"],
            }
            for index, presentation in enumerate(expected_presentations)
        ],
        "emitted_protocol_update_order": list(range(1, 21)),
    }):
        raise RuntimeError("TASK03 schedule does not match the actual frozen TASK02 dataloader")
    train_table = pq.read_table(TASK03_ROOT / "data/task03_train_seed17_schedule20001_20020.parquet")
    train_rows = train_table.to_pylist()
    source_rows = pq.read_table(N20_PARQUET_PATH).to_pylist()
    expected_rows = _prepare_training_rows(source_rows, expected_presentations, task_ids)
    if canonical_bytes(train_rows) != canonical_bytes(expected_rows):
        raise RuntimeError("TASK03 Parquet rows differ from the exact frozen N20 source-derived schedule")
    emitted_rows = train_rows
    for batch_index, planned in enumerate(expected_batches):
        batch = emitted_rows[batch_index * 4 : batch_index * 4 + 4]
        if [str(row["extra_info"]["task_id"]) for row in batch] != planned["task_ids"]:
            raise RuntimeError(f"TASK03 stored Parquet does not replay frozen shuffled task batch {batch_index + 1}")
        if any(int(row["extra_info"]["schedule_update"]) != int(planned["schedule_update_namespace"]) for row in batch):
            raise RuntimeError(f"TASK03 stored Parquet has a shuffled schedule namespace mismatch at batch {batch_index + 1}")

    source_script = TASK02_TRAIN_SCRIPT_PATH.read_bytes()
    if (TASK03_ROOT / "runtime/turn_credit_pilot_train.py").read_bytes() != _patched_train_script(source_script):
        raise RuntimeError("TASK03 patched trainer does not match the exact frozen source+attestation patch")
    if (TASK03_ROOT / "runtime/task03_eval.py").read_bytes() != _patched_eval_script(N20_EVALUATOR_PATH.read_bytes()):
        raise RuntimeError("TASK03 generic evaluator does not match the frozen N20 evaluator adaptation")
    if manifest["counters_at_build"] != {
        "model_calls": 0, "target_model_reward_rollouts": 0, "optimizer_updates": 0,
        "critic_calls": 0, "teacher_forwards": 0, "blind_evaluation_trajectories": 0,
        "formal_evaluation_trajectories": 0, "task03_runner_started": False,
    }:
        raise RuntimeError("unexpected pre-model counters")
    expected_files = manifest["artifacts"]["files"]
    for rel, expected in expected_files.items():
        path = TASK03_ROOT / rel
        if not path.is_file() or path.stat().st_size != int(expected["bytes"]) or sha_file(path) != expected["sha256"]:
            raise RuntimeError(f"TASK03 generated artifact hash mismatch: {rel}")
    sums_path = TASK03_ROOT / "SHA256SUMS"
    sum_entries: set[str] = set()
    for line in sums_path.read_text(encoding="utf-8").splitlines():
        digest, relative = line.split("  ", 1)
        path = TASK03_ROOT / relative
        if not path.is_file() or sha_file(path) != digest:
            raise RuntimeError(f"SHA256SUMS mismatch: {relative}")
        if relative in sum_entries:
            raise RuntimeError(f"duplicate SHA256SUMS path: {relative}")
        sum_entries.add(relative)
    actual_files = {
        item.relative_to(TASK03_ROOT).as_posix()
        for item in TASK03_ROOT.rglob("*")
        if item.is_file()
        and item.name != "SHA256SUMS"
        and item.relative_to(TASK03_ROOT).parts[0] not in {"preflight", "status"}
    }
    if sum_entries != actual_files:
        raise RuntimeError("SHA256SUMS does not cover the exact TASK03 file inventory")
    run_status = TASK03_RUN / "status"
    if any((run_status / name).exists() for name in ("start_time", "exit_code", "launcher_pid")):
        raise RuntimeError("TASK03 runner status indicates a model stage already started")
    if list((TASK03_RUN / "checkpoints").glob("global_step_*")) or list((TASK03_RUN / "exports").glob("global_step_*")):
        raise RuntimeError("TASK03 checkpoint/export output exists before authorization")
    if (TASK03_ROOT / "status/TASK03_MODEL_CALL_AUTHORIZED.json").exists():
        raise RuntimeError("TASK03 model-call authorization exists; pre-model verifier must not run after authorization")
    base_preflight = TASK03_ROOT / "preflight/task03_base_runtime_matched_preflight.json"
    if base_preflight.exists():
        preflight_doc = json.loads(base_preflight.read_text(encoding="utf-8"))
        if (
            preflight_doc.get("status") != "TASK03_EVAL_MODEL_FREE_PREFLIGHT_PASS"
            or preflight_doc.get("condition") != "TASK03_BASE_RUNTIME_MATCHED"
            or preflight_doc.get("manifest_sha256") != EVAL_MANIFEST_SHA256
            or preflight_doc.get("model_calls") != 0
            or preflight_doc.get("optimizer_updates") != 0
            or preflight_doc.get("critic_calls") != 0
            or preflight_doc.get("teacher_forwards") != 0
        ):
            raise RuntimeError("TASK03 BASE model-free evaluation preflight is invalid")
        adapter_probe = preflight_doc.get("adapter_probe")
        if not isinstance(adapter_probe, dict) or adapter_probe.get("status") != "N20_TERMIGEN_ADAPTER_MODULE_MODEL_FREE_PASS":
            raise RuntimeError("TASK03 BASE preflight lacks its model-free terminal adapter probe")
        if any(
            adapter_probe.get(counter) != 0
            for counter in ("model_calls", "optimizer_updates", "critic_calls", "teacher_forwards")
        ):
            raise RuntimeError("TASK03 terminal adapter probe unexpectedly reports a model/training counter")
    free = shutil.disk_usage("/mnt/data").free
    projected_free = free - TASK03_TASK04_PROJECTED_BYTES
    if projected_free < DISK_GUARD_BYTES:
        raise RuntimeError(
            "current projected TASK03+TASK04 disk free below guard: "
            f"free={free}, planned={TASK03_TASK04_PROJECTED_BYTES}, projected={projected_free}, guard={DISK_GUARD_BYTES}"
        )
    gpus = _gpu_snapshot()
    ps = subprocess.run(["ps", "-eo", "args="], check=True, capture_output=True, text=True)
    task03_processes = [
        line.strip() for line in ps.stdout.splitlines()
        if "formal_v23_weekly_task03_grpo_length_20260928" in line
        and ("turn_credit_pilot_train.py" in line or "task03_eval.py" in line or "launch_task03.sh" in line)
    ]
    if task03_processes:
        raise RuntimeError(f"unexpected TASK03 runner/evaluator process already active: {task03_processes}")
    return {
        "status": "TASK03_MODEL_FREE_VERIFY_PASS",
        "manifest_sha256": sha_file(manifest_path),
        "free_disk_bytes": free,
        "planned_task03_task04_bytes_with_contingency": TASK03_TASK04_PROJECTED_BYTES,
        "projected_free_disk_bytes": projected_free,
        "gpus": gpus,
        "task03_processes": task03_processes,
        "model_calls": 0,
        "target_model_reward_rollouts": 0,
        "optimizer_updates": 0,
        "critic_calls": 0,
        "teacher_forwards": 0,
        "blind_evaluation_trajectories": 0,
        "formal_evaluation_trajectories": 0,
        "task03_runner_started": False,
    }


def main() -> None:
    parser = argparse.ArgumentParser()
    group = parser.add_mutually_exclusive_group(required=True)
    group.add_argument("--build", action="store_true")
    group.add_argument("--verify-only", action="store_true")
    args = parser.parse_args()
    result = build() if args.build else verify_only()
    print(json.dumps(result, sort_keys=True, indent=2), flush=True)


if __name__ == "__main__":
    main()
