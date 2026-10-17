#!/usr/bin/env python3
"""One-shot Task86 action-only Terminal SFT runner.

The parent process performs model-free identity/resource gates, fsyncs a unique
claim, then starts one eight-GPU Trainer job. Worker mode is reachable only
through that parent. No resume or retry path exists.
"""
from __future__ import annotations

import argparse
import hashlib
from importlib.metadata import PackageNotFoundError, version
import json
import math
import os
from pathlib import Path
import re
import signal
import socket
import subprocess
import sys
import tempfile
import time
from typing import Any, Mapping, Sequence


TASK_ROOT = Path("/mnt/data/ywj/task86_sft_grpo_20261018")
MODEL_ROOT = Path("/mnt/data/ywj/task83_sft_cpu_audit_20261017/cpu_impl/status/sft_candidate1_qwen3_8b_merged_seed17")
MODEL_RECEIPT = Path("/mnt/data/ywj/task83_sft_cpu_audit_20261017/cpu_impl/status/TASK83_MERGE_RECOVERY_RECEIPT_V2.json")
DATA_JSONL = TASK_ROOT / "data/task86_sft_examples.jsonl"
DATA_MANIFEST = TASK_ROOT / "data/task86_sft_data_manifest.json"
SPLIT_MANIFEST = TASK_ROOT / "manifests/task86_split_eval_manifest.json"
CONFIG_PATH = TASK_ROOT / "manifests/TASK86_SFT_CONFIG.json"
ATTEMPT_ID = "RECOVERY03"
AUTHORIZATION_PATH = TASK_ROOT / "manifests/TASK86_SFT_RECOVERY03_AUTH.json"
PREFLIGHT_PATH = TASK_ROOT / "status/task86_sft_recovery03_preflight.json"
CLAIM_PATH = TASK_ROOT / "status/TASK86_SFT_RECOVERY03_CLAIM.json"
RUN_ROOT = TASK_ROOT / "runs/sft_terminal_action_lora_seed17_recovery03"
ADAPTER_ROOT = RUN_ROOT / "adapter"
EVENTS_PATH = RUN_ROOT / "events.jsonl"
LAUNCH_LOG_PATH = RUN_ROOT / "torchrun.log"
TRANSFORMERS_OVERLAY_ROOT = TASK_ROOT / "runtime/recovery03/python_overlay"
TRANSFORMERS_PACKAGE_ROOT = TRANSFORMERS_OVERLAY_ROOT / "transformers"
TRANSFORMERS_PATCHED_TRAINER = TRANSFORMERS_PACKAGE_ROOT / "trainer.py"
TRANSFORMERS_BASE_TRAINER = Path(
    "/mnt/data/ywj/rlsd_terminal_runtime08/venv/lib/python3.12/site-packages/transformers/trainer.py"
)
TRANSFORMERS_PATCH_PATH = TASK_ROOT / "recovery03/transformers-4.53.0-fsdp-v1.patch"
EXPECTED_BASE_TRAINER_SHA256 = "59bfefda3c026dbf3c05ba1ff235ca2b9e044bc6c2c4f0603ac165218fd7812d"
EXPECTED_PATCHED_TRAINER_SHA256 = "5439ffe070b77685d77dc236356d0e8631c4ae0de4f0250f61ae5ef259aa1e88"
EXPECTED_TRANSFORMERS_PATCH_SHA256 = "8eed6017af279f169270889a13daecb4aac9a10178a16497db0d82e34660d9ee"
EXPECTED_TRANSFORMERS_OVERLAY_INVENTORY_SHA256 = "6baace54ec6cae370cd0074079a774edb9e11d3ed7ca864ad1891be2bb05d912"
ATTEMPT01_EVIDENCE = {
    TASK_ROOT / "status/TASK86_SFT_CLAIM.json":
        "da1266b390426b8608b5420b4849805152d5060cabacef5da53aba64b866be64",
    TASK_ROOT / "status/task86_sft_model_free_preflight.json":
        "606e6ceaea7e8beb918076db46ee668609dc2595b127477af88d4286f64d2aa8",
    TASK_ROOT / "status/TASK86_SFT_ATTEMPT01_CLOSEOUT.md":
        "dfc7312e5e38e061cae966fc52fe71d29fb9690629d25ebb09c7070ca65a541e",
}
REPLACEMENT02_EVIDENCE = {
    TASK_ROOT / "status/TASK86_SFT_REPLACEMENT02_CLAIM.json":
        "f2e6c17752847b7ea8bc6bba13fd7e7ffc25251a4f53f36f09f589901923b995",
    TASK_ROOT / "status/task86_sft_replacement02_preflight.json":
        "f61b5dedfe46467484c98b4369bab9d83eb56ee92b27d563f29b68d3300b8d7e",
    TASK_ROOT / "runs/sft_terminal_action_lora_seed17_replacement02/events.jsonl":
        "aad31cfd58fceaabf38265c1d1210d71f5e45475a0fb6d861d7140154154d40a",
    TASK_ROOT / "status/TASK86_SFT_REPLACEMENT02_CLOSEOUT.md":
        "5357e4bad36166efaa948b1618ebfc5c9825f2d23fd1ebe56c48272256fbdacd",
}
EXPECTED_DATA_SHA256 = "11f52c2d62e69085d1c877e8e6313e45856e7fe99431b0cd0c7dc9149fae9563"
EXPECTED_DATA_MANIFEST_SHA256 = "9e1c44d6820ef2279496c43b767577b2be5ad95b2e6359e2a5d0e9a12b75e3ab"
EXPECTED_SPLIT_SHA256 = "b529ca5322cff1e7c7dfebf78075ab2a04cb4cc6e5efb953e5a7ec736d8a9b7e"
EXPECTED_BASE_TREE_SHA256 = "54d03d8193142a59c7ca05cc15cf504d64bd64d52583ebb340871bb4675e43db"
EXPECTED_RECEIPT_SHA256 = "14760d3e9f004b15f13bd44b1b153ea2652d0df796ba5b288cd9c22a7d601402"
EXPECTED_CONFIG_SHA256 = "e61655bab27d965cccdcf5d598c74008279948c711a782b5db72d5b748bc194b"
EXPECTED_AUTHORIZATION_SHA256 = "fe62270c511e7dab970ca53f3af78c7561def36d93df99d1409b95db3b8d13ed"
EXPECTED_EXAMPLES = 135
WORLD_SIZE = 8
EXPECTED_GPU_UUIDS = [
    "GPU-76a1c4d1-4f62-4d52-081d-0d3406025924",
    "GPU-acf45575-d38e-c4f6-eff6-6eb5639971d7",
    "GPU-a5a1b54a-771d-5aaf-b0da-4d0d660d9c39",
    "GPU-73ef710e-5c90-9bda-cd02-40f0295154ec",
    "GPU-c864a3c2-62de-9294-0351-07ac36735d4f",
    "GPU-218deb0f-9e30-8fd0-a9e3-dd04e1962d7a",
    "GPU-dcc8a9a9-80db-18d6-12fe-535337516dc7",
    "GPU-5445fba8-bd1c-f11f-889b-280f85e7859c",
]
MIN_FREE_BYTES = 300_000_000_000
DISK_RESERVATION_BYTES = 250_000_000_000
MAX_WALL_SECONDS = 3 * 60 * 60
EXPECTED_PYTHON = "/mnt/data/ywj/rlsd_terminal_runtime08/venv/bin/python"
EXPECTED_PACKAGES = {
    "torch": "2.7.0+cu128",
    "transformers": "4.53.0",
    "peft": "0.15.2",
    "accelerate": "1.8.1",
    "datasets": "3.6.0",
}


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with Path(path).open("rb") as stream:
        for block in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest()


def write_fsync(path: Path, value: Mapping[str, Any], *, exclusive: bool = False) -> None:
    path.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
    payload = (json.dumps(value, sort_keys=True, indent=2) + "\n").encode("utf-8")
    if exclusive:
        fd, temp_name = tempfile.mkstemp(prefix=f".{path.name}.", suffix=".tmp",
                                         dir=path.parent)
        temp_path = Path(temp_name)
        try:
            with os.fdopen(fd, "wb") as stream:
                stream.write(payload)
                stream.flush()
                os.fsync(stream.fileno())
            # Hard-link publication is atomic and refuses to replace an existing claim.
            os.link(temp_path, path)
            dir_fd = os.open(path.parent, os.O_RDONLY)
            try:
                os.fsync(dir_fd)
            finally:
                os.close(dir_fd)
        finally:
            try:
                temp_path.unlink()
            except FileNotFoundError:
                pass
        dir_fd = os.open(path.parent, os.O_RDONLY)
        try:
            os.fsync(dir_fd)
        finally:
            os.close(dir_fd)
        return
    fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
    with os.fdopen(fd, "wb") as stream:
        stream.write(payload)
        stream.flush()
        os.fsync(stream.fileno())
    dir_fd = os.open(path.parent, os.O_RDONLY)
    try:
        os.fsync(dir_fd)
    finally:
        os.close(dir_fd)


def _load_json(path: Path) -> Any:
    return json.loads(Path(path).read_text(encoding="utf-8"))


def validate_base_tree() -> dict[str, Any]:
    if sha256_file(MODEL_RECEIPT) != EXPECTED_RECEIPT_SHA256:
        raise ValueError("Task83 M0 receipt SHA256 mismatch")
    receipt = _load_json(MODEL_RECEIPT)
    if receipt.get("status") != "RECOVERED_BY_POSTEXPORT_VALIDATION":
        raise ValueError("Task83 M0 receipt is not a validated export")
    if receipt.get("final_tree_inventory_sha256") != EXPECTED_BASE_TREE_SHA256:
        raise ValueError("Task83 M0 tree identity differs from frozen Task86 binding")
    expected = {row["path"]: (int(row["size_bytes"]), row["sha256"])
                for row in receipt["final_files"]}
    if len(expected) != 14 or not MODEL_ROOT.is_dir() or MODEL_ROOT.is_symlink():
        raise ValueError("Task83 M0 model root/file inventory is invalid")
    actual_paths = set()
    for path in sorted(MODEL_ROOT.rglob("*")):
        if path.is_symlink():
            raise ValueError("Task83 M0 contains an unexpected symlink")
        if path.is_file():
            actual_paths.add(path.relative_to(MODEL_ROOT).as_posix())
    if actual_paths != set(expected):
        raise ValueError("Task83 M0 file set differs from immutable receipt")
    for rel, (size, digest) in expected.items():
        path = MODEL_ROOT / rel
        if path.stat().st_size != size or sha256_file(path) != digest:
            raise ValueError(f"Task83 M0 receipt mismatch: {rel}")
    return {"tree_inventory_sha256": EXPECTED_BASE_TREE_SHA256,
            "receipt_sha256": EXPECTED_RECEIPT_SHA256,
            "file_count": len(expected),
            "bytes": sum(size for size, _ in expected.values())}


def validate_dataset() -> dict[str, Any]:
    if sha256_file(DATA_JSONL) != EXPECTED_DATA_SHA256:
        raise ValueError("Task86 SFT examples SHA256 mismatch")
    if sha256_file(DATA_MANIFEST) != EXPECTED_DATA_MANIFEST_SHA256:
        raise ValueError("Task86 SFT manifest SHA256 mismatch")
    if sha256_file(SPLIT_MANIFEST) != EXPECTED_SPLIT_SHA256:
        raise ValueError("Task86 split manifest SHA256 mismatch")
    manifest = _load_json(DATA_MANIFEST)
    split = _load_json(SPLIT_MANIFEST)
    if manifest.get("status") != "MODEL_FREE_SFT_DATA_PREFLIGHT_PASS":
        raise ValueError("SFT data preflight status is not PASS")
    if manifest.get("model_calls") != 0 or manifest.get("model_loads") != 0:
        raise ValueError("SFT dataset preparation unexpectedly reports model activity")
    train_ids = set(split["train_task_ids"])
    heldout_ids = set(split["heldout_eval_task_ids"])
    if len(train_ids) != 10 or len(heldout_ids) != 10 or train_ids & heldout_ids:
        raise ValueError("Task86 train/eval task split is invalid")
    rows = []
    seen_ids: set[str] = set()
    seen_rollout_turns: set[tuple[str, int]] = set()
    for line in DATA_JSONL.read_text(encoding="utf-8").splitlines():
        if not line.strip():
            continue
        row = json.loads(line)
        if row["task_id"] not in train_ids or row["task_id"] in heldout_ids:
            raise ValueError("heldout or unknown task leaked into SFT data")
        if row["example_id"] in seen_ids:
            raise ValueError("duplicate SFT example ID")
        key = (row["rollout_id"], int(row["turn_index"]))
        if key in seen_rollout_turns:
            raise ValueError("duplicate SFT rollout turn")
        seen_ids.add(row["example_id"])
        seen_rollout_turns.add(key)
        ids, labels = row["input_ids"], row["labels"]
        mask, attn = row["action_loss_mask"], row["attention_mask"]
        if not ids or not (len(ids) == len(labels) == len(mask) == len(attn)):
            raise ValueError("SFT token/mask lengths do not align")
        if any(int(bit) not in (0, 1) for bit in mask):
            raise ValueError("SFT action mask is not binary")
        if any((int(label) != -100) != bool(bit) for label, bit in zip(labels, mask)):
            raise ValueError("SFT labels are not exactly the frozen action mask")
        if not all(int(bit) == 1 for bit in attn):
            raise ValueError("unexpected padding in frozen SFT example")
        rows.append(row)
    if len(rows) != EXPECTED_EXAMPLES or len(seen_ids) != EXPECTED_EXAMPLES:
        raise ValueError("Task86 SFT example count differs from frozen 135")
    if manifest.get("sft_action_examples") != len(rows):
        raise ValueError("SFT data manifest example count mismatch")
    if not manifest.get("truncation") is False:
        raise ValueError("SFT data manifest indicates truncation")
    return {"examples": len(rows), "unique_rollout_turns": len(seen_rollout_turns),
            "train_task_count": len(train_ids), "eval_task_count": len(heldout_ids),
            "max_sequence_length": max(len(row["input_ids"]) for row in rows),
            "successful_rollouts": manifest["source_counts"]["train_success_rollouts"],
            "dataset_sha256": EXPECTED_DATA_SHA256,
            "data_manifest_sha256": EXPECTED_DATA_MANIFEST_SHA256,
            "split_manifest_sha256": EXPECTED_SPLIT_SHA256}


def _resource_snapshot() -> dict[str, Any]:
    if socket.gethostname() != "lh4090-node031":
        raise RuntimeError("Task86 GPU run is restricted to lh4090-node031")
    gpu = subprocess.run(
        ["nvidia-smi", "--query-gpu=index,uuid,memory.used,memory.total,utilization.gpu",
         "--format=csv,noheader,nounits"], check=True, capture_output=True, text=True, timeout=20)
    rows = [line.strip() for line in gpu.stdout.splitlines() if line.strip()]
    if len(rows) != WORLD_SIZE:
        raise RuntimeError(f"expected 8 GPUs, observed {len(rows)}")
    observed_uuids = [row.split(",")[1].strip() for row in rows]
    if observed_uuids != EXPECTED_GPU_UUIDS:
        raise RuntimeError("GPU UUID/order differs from the Task86 frozen host inventory")
    compute = subprocess.run(
        ["nvidia-smi", "--query-compute-apps=pid,process_name,used_memory",
         "--format=csv,noheader,nounits"], check=True, capture_output=True, text=True, timeout=20)
    if compute.stdout.strip():
        raise RuntimeError("compute PID already owns GPU access; do not interrupt or share")
    mem = subprocess.run(["free", "-b"], check=True, capture_output=True, text=True, timeout=10).stdout
    mem_line = next((line for line in mem.splitlines() if line.startswith("Mem:")), None)
    if not mem_line:
        raise RuntimeError("cannot read host memory")
    mem_fields = mem_line.split()
    available_ram = int(mem_fields[6])
    df = subprocess.run(["df", "-B1", "--output=avail", str(TASK_ROOT)],
                        check=True, capture_output=True, text=True, timeout=10).stdout.splitlines()
    free_bytes = int(df[-1].strip())
    projected_free_bytes = free_bytes - DISK_RESERVATION_BYTES
    if projected_free_bytes < MIN_FREE_BYTES:
        raise RuntimeError(
            "Task86 projected free disk below task-specific 300GB floor after "
            f"250GB reservation: free={free_bytes}, projected={projected_free_bytes}")
    if available_ram < 64_000_000_000:
        raise RuntimeError(f"Task86 available host RAM below 64GB: {available_ram}")
    if any(int(row.split(",")[2].strip()) > 128 for row in rows):
        raise RuntimeError("a GPU has nontrivial memory already allocated")
    return {"hostname": socket.gethostname(), "gpu_rows": rows,
            "compute_applications": [], "available_ram_bytes": available_ram,
            "free_disk_bytes": free_bytes, "disk_reservation_bytes": DISK_RESERVATION_BYTES,
            "projected_free_disk_bytes": projected_free_bytes,
            "minimum_projected_free_disk_bytes": MIN_FREE_BYTES}


def validate_batch_contract(training_args: Any, runtime_world_size: int,
                            runtime_rank: int = 0, local_rank: int = 0) -> dict[str, int]:
    """Validate per-process Trainer settings against the distributed global batch."""
    world_size = int(runtime_world_size)
    rank = int(runtime_rank)
    local = int(local_rank)
    args_world_size = int(training_args.world_size)
    per_device = int(training_args.per_device_train_batch_size)
    accumulation = int(training_args.gradient_accumulation_steps)
    observed_train_batch_size = int(training_args.train_batch_size)
    effective_global = per_device * accumulation * world_size
    observed = {"runtime_rank": rank, "local_rank": local,
                "trainer_world_size": args_world_size,
                "runtime_world_size": world_size,
                "per_device_train_batch_size": per_device,
                "gradient_accumulation_steps": accumulation,
                "trainer_train_batch_size_process_local": observed_train_batch_size,
                "effective_global_batch_size": effective_global}
    if (args_world_size != WORLD_SIZE or world_size != WORLD_SIZE or rank < 0
            or rank >= world_size or local < 0 or local >= WORLD_SIZE or per_device != 1
            or accumulation != 1 or effective_global != WORLD_SIZE):
        raise RuntimeError(f"Task86 Replacement-02 batch contract mismatch: {observed}")
    return observed


def worker_batch_contract(training_args: Any, dist_module: Any,
                          environ: Mapping[str, str] = os.environ,
                          local_rank: int = 0) -> dict[str, int]:
    """Use the real worker's distributed world size, falling back to torchrun env."""
    if dist_module.is_initialized():
        runtime_world_size = int(dist_module.get_world_size())
        runtime_rank = int(dist_module.get_rank())
    else:
        runtime_world_size = int(environ.get("WORLD_SIZE", "0"))
        runtime_rank = int(environ.get("RANK", "-1"))
    return validate_batch_contract(training_args, runtime_world_size, runtime_rank, local_rank)


def validate_recovery03_authorization() -> dict[str, Any]:
    if sha256_file(AUTHORIZATION_PATH) != EXPECTED_AUTHORIZATION_SHA256:
        raise ValueError("Task86 Recovery-03 authorization manifest hash mismatch")
    auth = _load_json(AUTHORIZATION_PATH)
    expected = {
        "attempt_id": ATTEMPT_ID,
        "authorization_source": "https://github.com/Back2p/RLSD-Terminal/issues/1#issuecomment-6237916032",
        "authorized_operation": "one fresh Task86 Recovery-03 Terminal SFT execution; no resume or retry",
        "authorization_scope": "single independent Recovery-03 SFT only; no Recovery-04",
        "source_attempt01_commit": "e35c9f7c3ae6378b14dc352b9a935709f61f28b8",
        "attempt01_evidence_sha256": {path.name: digest
                                       for path, digest in ATTEMPT01_EVIDENCE.items()},
        "replacement02_evidence_sha256": {path.name: digest
                                           for path, digest in REPLACEMENT02_EVIDENCE.items()},
        "config_sha256": EXPECTED_CONFIG_SHA256,
        "base_model_tree_sha256": EXPECTED_BASE_TREE_SHA256,
        "base_model_receipt_sha256": EXPECTED_RECEIPT_SHA256,
        "dataset_sha256": EXPECTED_DATA_SHA256,
        "data_manifest_sha256": EXPECTED_DATA_MANIFEST_SHA256,
        "split_manifest_sha256": EXPECTED_SPLIT_SHA256,
        "real_action_examples": EXPECTED_EXAMPLES,
        "zero_weight_padding_rows": 1,
        "epochs": 1,
        "planned_optimizer_updates": 17,
        "per_device_train_batch_size": 1,
        "gradient_accumulation_steps": 1,
        "world_size": WORLD_SIZE,
        "effective_global_batch_size": WORLD_SIZE,
        "learning_rate": 5e-5,
        "lora": {"r": 8, "alpha": 16, "dropout": 0.0,
                 "target_modules": ["q_proj", "k_proj", "v_proj", "o_proj"],
                 "bias": "none"},
        "optimizer": "adamw_torch",
        "run_root": str(RUN_ROOT),
        "preflight_path": str(PREFLIGHT_PATH),
        "claim_path": str(CLAIM_PATH),
        "minimum_projected_free_disk_bytes": MIN_FREE_BYTES,
        "peak_task86_incremental_disk_reservation_bytes": DISK_RESERVATION_BYTES,
        "transformers_version": "4.53.0",
        "transformers_base_trainer_sha256": EXPECTED_BASE_TRAINER_SHA256,
        "transformers_patch_sha256": EXPECTED_TRANSFORMERS_PATCH_SHA256,
        "transformers_patched_trainer_sha256": EXPECTED_PATCHED_TRAINER_SHA256,
        "transformers_overlay_inventory_sha256": EXPECTED_TRANSFORMERS_OVERLAY_INVENTORY_SHA256,
        "fsdp_version": 1,
        "resume": False,
        "retry": False,
        "recovery04": False,
    }
    for key, value in expected.items():
        if auth.get(key) != value:
            raise ValueError(f"Task86 Recovery-03 authorization mismatch: {key}")
    return auth


def _transformers_overlay_inventory_sha256() -> str:
    if not TRANSFORMERS_PACKAGE_ROOT.is_dir() or TRANSFORMERS_PACKAGE_ROOT.is_symlink():
        raise FileNotFoundError("Task86 Recovery-03 isolated Transformers package is absent")
    records = []
    for path in sorted(TRANSFORMERS_PACKAGE_ROOT.rglob("*")):
        if path.is_symlink():
            raise ValueError(f"Task86 Recovery-03 Transformers overlay contains symlink: {path}")
        if not path.is_file() or "__pycache__" in path.parts or path.suffix == ".pyc":
            continue
        records.append(f"{path.relative_to(TRANSFORMERS_OVERLAY_ROOT).as_posix()}\t{sha256_file(path)}")
    if not records or TRANSFORMERS_PATCHED_TRAINER.relative_to(TRANSFORMERS_OVERLAY_ROOT).as_posix() not in {
            row.split("\t", 1)[0] for row in records}:
        raise ValueError("Task86 Recovery-03 overlay inventory is incomplete")
    payload = ("\n".join(records) + "\n").encode("utf-8")
    return hashlib.sha256(payload).hexdigest()


def validate_transformers_runtime() -> dict[str, Any]:
    if version("transformers") != "4.53.0":
        raise RuntimeError("Task86 Recovery-03 requires pinned Transformers 4.53.0")
    if sha256_file(TRANSFORMERS_BASE_TRAINER) != EXPECTED_BASE_TRAINER_SHA256:
        raise ValueError("installed shared Transformers trainer.py differs from frozen base hash")
    if sha256_file(TRANSFORMERS_PATCH_PATH) != EXPECTED_TRANSFORMERS_PATCH_SHA256:
        raise ValueError("Task86 Recovery-03 FSDP patch file hash mismatch")
    if sha256_file(TRANSFORMERS_PATCHED_TRAINER) != EXPECTED_PATCHED_TRAINER_SHA256:
        raise ValueError("Task86 Recovery-03 patched trainer.py hash mismatch")
    inventory_sha = _transformers_overlay_inventory_sha256()
    if inventory_sha != EXPECTED_TRANSFORMERS_OVERLAY_INVENTORY_SHA256:
        raise ValueError("Task86 Recovery-03 Transformers overlay inventory hash mismatch")
    probe = (
        "import hashlib,json,pathlib,transformers,transformers.trainer as t,torch; "
        "from transformers import Trainer; "
        "p=pathlib.Path(t.__file__).resolve(); "
        "print(json.dumps({'version':transformers.__version__,'trainer_path':str(p),"
        "'trainer_sha256':hashlib.sha256(p.read_bytes()).hexdigest(),"
        "'trainer_class_module':Trainer.__module__,'cuda_initialized':torch.cuda.is_initialized()}))"
    )
    env = dict(os.environ)
    existing_pythonpath = env.get("PYTHONPATH", "")
    env["PYTHONPATH"] = (str(TRANSFORMERS_OVERLAY_ROOT) + os.pathsep + existing_pythonpath
                         if existing_pythonpath else str(TRANSFORMERS_OVERLAY_ROOT))
    env["CUDA_VISIBLE_DEVICES"] = ""
    env["FSDP_VERSION"] = "1"
    env["PYTHONDONTWRITEBYTECODE"] = "1"
    result = subprocess.run([EXPECTED_PYTHON, "-c", probe], env=env,
                            check=True, capture_output=True, text=True, timeout=90)
    selected = json.loads(result.stdout.strip().splitlines()[-1])
    if (selected.get("version") != "4.53.0"
            or selected.get("trainer_path") != str(TRANSFORMERS_PATCHED_TRAINER.resolve())
            or selected.get("trainer_sha256") != EXPECTED_PATCHED_TRAINER_SHA256
            or selected.get("trainer_class_module") != "transformers.trainer"
            or selected.get("cuda_initialized") is not False):
        raise RuntimeError(f"Task86 Recovery-03 patched Transformers import check failed: {selected}")
    return {"base_trainer_sha256": EXPECTED_BASE_TRAINER_SHA256,
            "patch_sha256": EXPECTED_TRANSFORMERS_PATCH_SHA256,
            "patched_trainer_sha256": EXPECTED_PATCHED_TRAINER_SHA256,
            "overlay_inventory_sha256": inventory_sha,
            "overlay_import_probe": selected,
            "fsdp_version_env": "1"}


def _preflight() -> dict[str, Any]:
    if sys.executable != EXPECTED_PYTHON:
        raise RuntimeError("Task86 requires the pinned Task83 Python 3.12.14 virtual environment")
    if (RUN_ROOT.exists() or RUN_ROOT.is_symlink() or CLAIM_PATH.exists()
            or CLAIM_PATH.is_symlink() or PREFLIGHT_PATH.exists() or PREFLIGHT_PATH.is_symlink()):
        raise RuntimeError("Task86 Recovery-03 path already exists; no retry/resume")
    auth = validate_recovery03_authorization()
    for path, expected_hash in ATTEMPT01_EVIDENCE.items():
        if not path.is_file() or sha256_file(path) != expected_hash:
            raise ValueError(f"Task86 Attempt-01 immutable evidence changed: {path.name}")
    for path, expected_hash in REPLACEMENT02_EVIDENCE.items():
        if not path.is_file() or sha256_file(path) != expected_hash:
            raise ValueError(f"Task86 Replacement-02 immutable evidence changed: {path.name}")
    if not all(path.is_file() for path in (DATA_JSONL, DATA_MANIFEST, SPLIT_MANIFEST,
                                          MODEL_RECEIPT, CONFIG_PATH)):
        raise FileNotFoundError("a frozen Task86/M0 input is missing")
    config_sha = sha256_file(CONFIG_PATH)
    if config_sha != EXPECTED_CONFIG_SHA256:
        raise ValueError("Task86 SFT config SHA256 differs from the runner binding")
    base = validate_base_tree()
    dataset = validate_dataset()
    observed_packages = {}
    for package, expected in EXPECTED_PACKAGES.items():
        try:
            observed = version(package)
        except PackageNotFoundError as exc:
            raise RuntimeError(f"required Task86 package is missing: {package}") from exc
        if observed != expected:
            raise RuntimeError(f"Task86 {package} version mismatch: {observed} != {expected}")
        observed_packages[package] = observed
    transformers_runtime = validate_transformers_runtime()
    return {"status": "TASK86_SFT_RECOVERY03_MODEL_FREE_PREFLIGHT_PASS", "attempt_id": ATTEMPT_ID,
            "authorization_manifest_sha256": EXPECTED_AUTHORIZATION_SHA256,
            "attempt01_evidence_sha256": {path.name: digest
                                           for path, digest in ATTEMPT01_EVIDENCE.items()},
            "replacement02_evidence_sha256": {path.name: digest
                                               for path, digest in REPLACEMENT02_EVIDENCE.items()},
            "base_model": base,
            "dataset": dataset,
            "config_sha256": config_sha,
            "transformers_runtime": transformers_runtime,
            "sft_config": {"epochs": 1, "world_size": 8,
                           "per_device_batch_size": 1, "gradient_accumulation": 1,
                           "effective_batch_size": 8, "expected_optimizer_updates": 17,
                           "real_examples": EXPECTED_EXAMPLES,
                           "zero_weight_padding_rows": 1,
                           "lr": 5e-5, "scheduler": "constant", "warmup_steps": 0,
                           "weight_decay": 0.0, "max_grad_norm": 1.0,
                           "bf16": True, "gradient_checkpointing": False,
                           "loss_reduction": "global mean of per-example mean action-token CE; zero-weight pad excluded",
                           "fsdp": "full_shard auto_wrap; Qwen3DecoderLayer; activation_checkpointing",
                           "lora": {"r": 8, "alpha": 16, "dropout": 0.0,
                                    "target_modules": ["q_proj", "k_proj", "v_proj", "o_proj"],
                                    "bias": "none"},
                           "optimizer": "adamw_torch", "seed": 17,
                           "resume": False, "checkpoint_strategy": "no intermediate checkpoint",
                           "final_artifact": "adapter only; merge to separate M2 tree"},
            "runtime": {"python": sys.version.split()[0],
                        "python_executable": sys.executable,
                        "packages": observed_packages,
                        "runner_sha256": sha256_file(Path(__file__).resolve()),
                        "torch_imported_in_isolated_probe": True,
                        "cuda_initialized": False, "model_loads": 0,
                        "generation": 0, "optimizer_updates": 0,
                        "endpoint_evaluations": 0}}


def _append_event(path: Path, event: Mapping[str, Any]) -> None:
    payload = (json.dumps(dict(event), sort_keys=True) + "\n").encode("utf-8")
    fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_APPEND, 0o600)
    try:
        os.write(fd, payload)
        os.fsync(fd)
    finally:
        os.close(fd)


def expected_sft_updates(real_examples: int = EXPECTED_EXAMPLES,
                         padding_rows: int = 1, world_size: int = WORLD_SIZE) -> int:
    if real_examples <= 0 or padding_rows < 0 or world_size <= 0:
        raise ValueError("invalid Task86 SFT batch plan")
    total = real_examples + padding_rows
    if total % world_size:
        raise ValueError("Task86 SFT rows must be exactly divisible across ranks")
    return total // world_size


def validate_source_commit(source_commit: str) -> str:
    if not re.fullmatch(r"[0-9a-f]{40}", source_commit):
        raise ValueError("Task86 execute requires the exact 40-character source commit SHA")
    return source_commit


def action_only_loss(logits, labels, sample_weights, global_active_examples, world_size):
    """Per-example action-token mean, globally averaged across FSDP ranks."""
    import torch
    import torch.nn.functional as F

    if logits.ndim != 3 or labels.ndim != 2:
        raise ValueError("expected [batch, sequence, vocab] logits and [batch, sequence] labels")
    if logits.shape[:2] != labels.shape:
        raise ValueError("Task86 logits/labels sequence shapes differ")
    if sample_weights.ndim != 1 or sample_weights.shape[0] != labels.shape[0]:
        raise ValueError("Task86 sample weights do not align with batch rows")
    if int(global_active_examples) <= 0 or int(world_size) <= 0:
        raise ValueError("Task86 global active-example denominator must be positive")
    shift_logits = logits[..., :-1, :].contiguous().float()
    shift_labels = labels[..., 1:].contiguous()
    token_loss = F.cross_entropy(
        shift_logits.view(-1, shift_logits.shape[-1]), shift_labels.view(-1),
        ignore_index=-100, reduction="none").view(shift_labels.shape)
    token_mask = shift_labels.ne(-100)
    counts = token_mask.sum(dim=1)
    if torch.any(counts == 0):
        raise ValueError("Task86 batch contains a row with no action target")
    per_example = (token_loss * token_mask).sum(dim=1) / counts
    weights = sample_weights.to(device=logits.device, dtype=per_example.dtype)
    return (per_example * weights).sum() * (int(world_size) / float(global_active_examples))


def _worker() -> None:
    # The worker can only be launched by the already-claimed parent process.
    if os.environ.get("TASK86_SFT_CLAIM_SHA256") != sha256_file(CLAIM_PATH):
        raise RuntimeError("worker is not bound to the consumed Task86 SFT claim")
    if int(os.environ.get("WORLD_SIZE", "0")) != WORLD_SIZE:
        raise RuntimeError("Task86 SFT requires exactly eight distributed ranks")
    rank = int(os.environ["RANK"])
    local_rank = int(os.environ["LOCAL_RANK"])
    import torch
    import torch.distributed as dist
    from peft import LoraConfig, TaskType, get_peft_model
    from transformers import (AutoModelForCausalLM, AutoTokenizer, Trainer,
                             TrainerCallback, TrainingArguments)
    import transformers.trainer as transformers_trainer

    selected_trainer_path = Path(transformers_trainer.__file__).resolve()
    if (selected_trainer_path != TRANSFORMERS_PATCHED_TRAINER.resolve()
            or sha256_file(selected_trainer_path) != EXPECTED_PATCHED_TRAINER_SHA256
            or Trainer.__module__ != "transformers.trainer"):
        raise RuntimeError("Task86 Recovery-03 worker imported an unbound Transformers Trainer")
    if os.environ.get("FSDP_VERSION") != "1":
        raise RuntimeError("Task86 Recovery-03 requires the frozen FSDP-v1 execution path")
    _append_event(EVENTS_PATH, {"event": "transformers_import_identity", "rank": rank,
                               "trainer_path": str(selected_trainer_path),
                               "trainer_sha256": EXPECTED_PATCHED_TRAINER_SHA256,
                               "fsdp_version_env": os.environ["FSDP_VERSION"]})

    torch.cuda.set_device(local_rank)
    torch.manual_seed(17)
    torch.cuda.manual_seed_all(17)
    examples = []
    for line in DATA_JSONL.read_text(encoding="utf-8").splitlines():
        if line.strip():
            row = json.loads(line)
            examples.append({"input_ids": row["input_ids"], "attention_mask": row["attention_mask"],
                             "labels": row["labels"], "sample_weight": 1.0,
                             "example_id": row["example_id"]})
    if len(examples) != EXPECTED_EXAMPLES:
        raise RuntimeError("training-time Task86 example count changed")
    # DistributedSampler pads to a multiple of world size. Add an explicit
    # zero-weight sentinel so every real row is used exactly once and none are
    # duplicated or dropped.
    padding = dict(examples[0])
    padding["sample_weight"] = 0.0
    padding["example_id"] = "__task86_zero_weight_padding__"
    examples.append(padding)
    if len(examples) % WORLD_SIZE:
        raise RuntimeError("Task86 distributed sample plan is not divisible by 8")

    class Collator:
        def __call__(self, features: Sequence[Mapping[str, Any]]) -> dict[str, Any]:
            if len(features) != 1:
                raise RuntimeError("Task86 requires per-device batch size exactly one")
            row = features[0]
            return {"input_ids": torch.tensor([row["input_ids"]], dtype=torch.long),
                    "attention_mask": torch.tensor([row["attention_mask"]], dtype=torch.long),
                    "labels": torch.tensor([row["labels"]], dtype=torch.long),
                    "sample_weight": torch.tensor([row["sample_weight"]], dtype=torch.float32)}

    class Task86Trainer(Trainer):
        def compute_loss(self, model, inputs, return_outputs=False, num_items_in_batch=None):
            batch = dict(inputs)
            weights = batch.pop("sample_weight").to(dtype=torch.float32)
            labels = batch.pop("labels")
            outputs = model(**batch, use_cache=False)
            local_weight = weights.sum().detach()
            global_weight = local_weight.clone()
            if dist.is_initialized():
                dist.all_reduce(global_weight, op=dist.ReduceOp.SUM)
                world = dist.get_world_size()
            else:
                world = 1
            loss = action_only_loss(outputs.logits, labels, weights,
                                    int(global_weight.item()), world)
            if not torch.isfinite(loss):
                raise RuntimeError("Task86 action-only loss is non-finite")
            return (loss, outputs) if return_outputs else loss

    class Progress(TrainerCallback):
        def on_log(self, args, state, control, logs=None, **kwargs):
            if rank == 0 and logs:
                _append_event(EVENTS_PATH, {"event": "trainer_log",
                    "global_step": int(state.global_step), "epoch": state.epoch,
                    "logs": {k: (float(v) if isinstance(v, (int, float)) else str(v))
                             for k, v in logs.items()}})
        def on_train_begin(self, args, state, control, **kwargs):
            if rank == 0:
                _append_event(EVENTS_PATH, {"event": "train_begin",
                    "expected_optimizer_updates": 17, "real_examples": EXPECTED_EXAMPLES,
                    "world_size": WORLD_SIZE, "batch_contract": batch_contract})
        def on_train_end(self, args, state, control, **kwargs):
            if rank == 0:
                _append_event(EVENTS_PATH, {"event": "train_end",
                    "global_step": int(state.global_step)})

    training_args = TrainingArguments(
        output_dir=str(RUN_ROOT / "trainer_state"),
        use_cpu=False, per_device_train_batch_size=1,
        gradient_accumulation_steps=1, num_train_epochs=1, max_steps=-1,
        learning_rate=5e-5, lr_scheduler_type="constant", warmup_steps=0,
        weight_decay=0.0, optim="adamw_torch", max_grad_norm=1.0, bf16=True,
        fsdp="full_shard auto_wrap",
        fsdp_config={"transformer_layer_cls_to_wrap": ["Qwen3DecoderLayer"],
                     "use_orig_params": True, "activation_checkpointing": True},
        gradient_checkpointing=False, ddp_find_unused_parameters=False,
        dataloader_drop_last=False, dataloader_num_workers=0,
        remove_unused_columns=False, save_strategy="no",
        logging_strategy="steps", logging_steps=1, report_to=[],
        seed=17, data_seed=17, disable_tqdm=True)
    batch_contract = worker_batch_contract(training_args, dist, local_rank=local_rank)

    _append_event(EVENTS_PATH, {"event": "rank_batch_contract", **batch_contract})

    # Complete the batch contract before any model weights are loaded.
    model = AutoModelForCausalLM.from_pretrained(
        str(MODEL_ROOT), local_files_only=True, trust_remote_code=False,
        torch_dtype=torch.bfloat16)
    model.config.use_cache = False
    model = get_peft_model(model, LoraConfig(
        r=8, lora_alpha=16, lora_dropout=0.0,
        target_modules=["q_proj", "k_proj", "v_proj", "o_proj"],
        bias="none", task_type=TaskType.CAUSAL_LM))
    trainable = [(name, p) for name, p in model.named_parameters() if p.requires_grad]
    if not trainable or any("lora_" not in name for name, _ in trainable):
        raise RuntimeError("Task86 expected only LoRA parameters to be trainable")
    trainer = Task86Trainer(model=model, args=training_args, train_dataset=examples,
                            data_collator=Collator(), callbacks=[Progress()])
    loader = trainer.get_train_dataloader()
    if len(loader) != 17:
        raise RuntimeError(f"Task86 expected exactly 17 batches per rank, got {len(loader)}")
    started = time.monotonic()
    result = trainer.train(resume_from_checkpoint=False)
    if int(trainer.state.global_step) != 17:
        raise RuntimeError(f"Task86 optimizer updates must equal 17, got {trainer.state.global_step}")
    trainer.save_model(str(ADAPTER_ROOT))
    if trainer.is_world_process_zero():
        tokenizer = AutoTokenizer.from_pretrained(str(MODEL_ROOT), local_files_only=True,
                                                   trust_remote_code=False, use_fast=True)
        tokenizer.save_pretrained(str(ADAPTER_ROOT))
        receipt = {"status": "TASK86_SFT_ADAPTER_COMPLETE", "global_step": 17,
                   "real_sft_action_examples": EXPECTED_EXAMPLES,
                   "zero_weight_padding_rows": 1, "world_size": WORLD_SIZE,
                   "metrics": result.metrics, "elapsed_seconds": time.monotonic()-started,
                   "adapter_sha256": sha256_file(ADAPTER_ROOT / "adapter_model.safetensors"),
                   "model_loads_per_rank": 1, "distributed_ranks": WORLD_SIZE,
                   "batch_contract": batch_contract,
                   "training_forward_microbatches": WORLD_SIZE * trainer.state.global_step,
                   "generation_requests": 0, "endpoint_evaluations": 0,
                   "optimizer_updates": int(trainer.state.global_step)}
        write_fsync(RUN_ROOT / "TASK86_SFT_RECEIPT.json", receipt, exclusive=True)


def execute(source_commit: str) -> int:
    source_commit = validate_source_commit(source_commit)
    if socket.gethostname() != "lh4090-node031":
        raise RuntimeError("Task86 SFT runner is restricted to lh4090-node031")
    preflight = _preflight()
    preflight["resources"] = _resource_snapshot()
    preflight["status"] = "TASK86_SFT_RECOVERY03_PREFLIGHT_READY_ONE_SHOT"
    write_fsync(PREFLIGHT_PATH, preflight, exclusive=True)
    # Claim is the single-use boundary. All source/data/model/resource checks
    # above are completed before it is created.
    claim = {"schema": "TASK86_SFT_RECOVERY03_ONE_SHOT_CLAIM_V1",
             "attempt_id": ATTEMPT_ID,
             "authorization": "GitHub Back2p/RLSD-Terminal Issue #1 comment 6237916032",
             "source_commit": source_commit,
             "created_at_epoch": time.time(), "hostname": socket.gethostname(),
             "preflight_sha256": sha256_file(PREFLIGHT_PATH),
             "runner_sha256": sha256_file(Path(__file__).resolve()),
             "authorization_manifest_sha256": EXPECTED_AUTHORIZATION_SHA256,
             "transformers_base_trainer_sha256": EXPECTED_BASE_TRAINER_SHA256,
             "transformers_patch_sha256": EXPECTED_TRANSFORMERS_PATCH_SHA256,
             "transformers_patched_trainer_sha256": EXPECTED_PATCHED_TRAINER_SHA256,
             "transformers_overlay_inventory_sha256": EXPECTED_TRANSFORMERS_OVERLAY_INVENTORY_SHA256,
             "fsdp_version": 1,
             "config_sha256": preflight["config_sha256"],
             "model_tree_sha256": EXPECTED_BASE_TREE_SHA256,
             "dataset_sha256": EXPECTED_DATA_SHA256,
             "data_manifest_sha256": EXPECTED_DATA_MANIFEST_SHA256,
             "split_manifest_sha256": EXPECTED_SPLIT_SHA256,
             "planned_epochs": 1, "planned_updates": 17,
             "run_root": str(RUN_ROOT),
             "effective_batch_contract": {"per_device_batch": 1,
                                           "gradient_accumulation": 1,
                                           "world_size": WORLD_SIZE,
                                           "effective_global_batch": WORLD_SIZE},
             "resume": False, "retry": False, "recovery04": False,
             "status": "CLAIM_CONSUMED"}
    write_fsync(CLAIM_PATH, claim, exclusive=True)
    RUN_ROOT.mkdir(parents=True, exist_ok=False, mode=0o700)
    env = dict(os.environ)
    env["TASK86_SFT_CLAIM_SHA256"] = sha256_file(CLAIM_PATH)
    env["FSDP_VERSION"] = "1"
    env["CUDA_VISIBLE_DEVICES"] = ",".join(EXPECTED_GPU_UUIDS)
    env["PYTHONPATH"] = str(TRANSFORMERS_OVERLAY_ROOT)
    command = [sys.executable, "-m", "torch.distributed.run", "--standalone",
               "--nnodes=1", f"--nproc_per_node={WORLD_SIZE}", str(Path(__file__).resolve()),
               "--worker"]
    with LAUNCH_LOG_PATH.open("xb", buffering=0) as launch_log:
        start = subprocess.Popen(command, env=env, stdout=launch_log,
                                 stderr=subprocess.STDOUT, start_new_session=True)
        try:
            rc = start.wait(timeout=MAX_WALL_SECONDS)
        except subprocess.TimeoutExpired:
            os.killpg(start.pid, signal.SIGTERM)
            try:
                start.wait(timeout=15)
            except subprocess.TimeoutExpired:
                os.killpg(start.pid, signal.SIGKILL)
                start.wait()
            os.fsync(launch_log.fileno())
            raise TimeoutError("Task86 Recovery-03 SFT exceeded the frozen 3-hour wall cap; no retry")
        os.fsync(launch_log.fileno())
    if rc != 0:
        raise RuntimeError(f"Task86 Recovery-03 SFT subprocess failed with exit {rc}; log={LAUNCH_LOG_PATH}; no retry")
    receipt_path = RUN_ROOT / "TASK86_SFT_RECEIPT.json"
    receipt = _load_json(receipt_path)
    if receipt.get("status") != "TASK86_SFT_ADAPTER_COMPLETE" or receipt.get("global_step") != 17:
        raise RuntimeError("Task86 Recovery-03 SFT completion receipt is invalid; no retry")
    return 0


def main() -> int:
    parser = argparse.ArgumentParser()
    group = parser.add_mutually_exclusive_group(required=True)
    group.add_argument("--preflight-only", action="store_true")
    group.add_argument("--execute", action="store_true")
    group.add_argument("--worker", action="store_true")
    parser.add_argument("--source-commit")
    args = parser.parse_args()
    if args.preflight_only:
        report = _preflight()
        report["resources"] = _resource_snapshot()
        print(json.dumps(report, sort_keys=True))
        return 0
    if args.worker:
        _worker()
        return 0
    if not args.source_commit:
        parser.error("--execute requires --source-commit <full Git commit SHA>")
    return execute(args.source_commit)


if __name__ == "__main__":
    raise SystemExit(main())
