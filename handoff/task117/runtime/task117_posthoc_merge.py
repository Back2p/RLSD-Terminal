#!/usr/bin/env python3
"""One-shot CPU merge for the independently audited Task115 post-hoc adapter."""
from __future__ import annotations

import argparse
import datetime as dt
import gc
import hashlib
import importlib.metadata
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import time
import uuid


REPO_ROOT = Path(__file__).resolve().parents[3]
TASK116_VERDICT_PATH = REPO_ROOT / "handoff/task116/TASK116_ADAPTER_VERDICT.json"
TASK115_ATTEMPT_ROOT = Path("/mnt/data/ywj/task115_sft_only_20261021/attempt_01")
TASK115_RUN_ROOT = TASK115_ATTEMPT_ROOT / "run"
TASK115_ADAPTER_ROOT = TASK115_RUN_ROOT / "adapter"
TASK115_CLAIM = TASK115_ATTEMPT_ROOT / "TASK98_SFT_ONLY_CLAIM.json"
TASK115_CONSUMED = TASK115_ATTEMPT_ROOT / "TASK98_SFT_ONLY_CLAIM.json.consumed.json"
TASK115_RUN_STARTED = TASK115_RUN_ROOT / "TASK98_SFT_ONLY_RUN_STARTED.json"
TASK115_FAILURE = TASK115_RUN_ROOT / "TASK98_SFT_ONLY_FAILURE.json"
TASK115_COMPLETION = TASK115_RUN_ROOT / "TASK98_SFT_ONLY_COMPLETION_RECEIPT.json"

M0_ROOT = Path(
    "/mnt/data/ywj/task83_sft_cpu_audit_20261017/cpu_impl/status/"
    "sft_candidate1_qwen3_8b_merged_seed17"
)
M0_RECEIPT = M0_ROOT.parent / "TASK83_MERGE_RECOVERY_RECEIPT_V2.json"

TASK117_ROOT = Path("/mnt/data/ywj/task117_posthoc_cpu_merge_20261021")
CLAIM_PATH = TASK117_ROOT / "status/TASK117_POSTHOC_MERGE_CLAIM.json"
RUN_STARTED_PATH = TASK117_ROOT / "status/TASK117_RUN_STARTED.json"
FAILURE_PATH = TASK117_ROOT / "status/TASK117_FAILURE.json"
MERGE_RECEIPT_PATH = TASK117_ROOT / "status/TASK117_MERGE_RECEIPT.json"
STAGING_ROOT = TASK117_ROOT / ".staging/M2_POSTHOC_CANDIDATE"
OUTPUT_ROOT = TASK117_ROOT / "models/M2_POSTHOC_CANDIDATE"
LOG_PATH = TASK117_ROOT / "evidence/TASK117_MERGE_EVENTS.jsonl"

SCHEMA = "TASK117_POSTHOC_MERGE_CLAIM_V1"
TASK116_COMMIT = "7bf46d18334622368b4ad6c6cc7a5335989f9f04"
TASK116_VERDICT_SHA256 = "284379da3398c9fb18eec505a0f1470411d9915609228804294152c3f346929d"
TASK115_CLAIM_SHA256 = "a1a58ff2c0b2c8c541ec21ebb51489a08a979a87fccaaf8a850fa17e7c35954b"
TASK115_CONSUMED_SHA256 = "7b0f3b0a7286f63fa91ede64fb01066383889ffeddde2b4faa0893f5bff3780b"
TASK115_RUN_STARTED_SHA256 = "502ba9af817155472c19a669f5c232532077e4e6c80ad9973ff9d4acf558a4e4"
TASK115_FAILURE_SHA256 = "ae2395f2d89ffed4165f983542248406bcd54a6ad34f613e683081ad2e4196ef"
M0_TREE_SHA256 = "54d03d8193142a59c7ca05cc15cf504d64bd64d52583ebb340871bb4675e43db"
M0_RECEIPT_SHA256 = "14760d3e9f004b15f13bd44b1b153ea2652d0df796ba5b288cd9c22a7d601402"
M0_CONFIG_SHA256 = "f7c4eadfbbf522470667b797a3c89be2524832d2d599797248dc304fff447c30"
ADAPTER_TREE_SHA256 = "7588c5f71f47f186aef538cbe20b52d0eba2cde0ee4df44222e050631440733b"
ADAPTER_WEIGHTS_SHA256 = "aa397321f813d8b332b86d0ccb87bb307f5d58cef2267a7880286608634678c6"
LORA_TARGETS = ("q_proj", "k_proj", "v_proj", "o_proj")

# Conservative CPU merge gate, aligned with the proven Task86 CPU merger.
DISK_RESERVATION_BYTES = 250_000_000_000
MIN_PROJECTED_FREE_BYTES = 300_000_000_000
MIN_AVAILABLE_RAM_BYTES = 64_000_000_000
EXPECTED_M0_FILE_COUNT = 14
EXPECTED_ADAPTER_FILE_COUNT = 11
EXPECTED_QWEN3_LAYERS = 36


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for block in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest()


def inventory(root: Path) -> tuple[str, list[dict[str, object]]]:
    if not root.is_dir() or root.is_symlink():
        raise RuntimeError(f"model root must be a real directory: {root}")
    rows: list[dict[str, object]] = []
    for path in sorted(root.rglob("*")):
        if path.is_symlink():
            raise RuntimeError(f"symlink is forbidden in model tree: {path}")
        if path.is_file():
            rows.append({
                "path": path.relative_to(root).as_posix(),
                "size_bytes": path.stat().st_size,
                "sha256": sha256_file(path),
            })
    # Task116/M0 receipts use the repository's canonical sorted file-inventory
    # identity: SHA256(canonical JSON(rows)), with sorted object keys and no
    # trailing newline. Keep this identical for both frozen inputs and output.
    canonical = json.dumps(
        rows, sort_keys=True, separators=(",", ":"), ensure_ascii=False,
    ).encode("utf-8")
    return hashlib.sha256(canonical).hexdigest(), rows


def _require_file(path: Path, expected_sha256: str, label: str) -> str:
    if not path.is_file() or path.is_symlink():
        raise FileNotFoundError(f"{label} missing or not a regular file: {path}")
    actual = sha256_file(path)
    if actual != expected_sha256:
        raise RuntimeError(f"{label} SHA256 mismatch: {path}")
    return actual


def validate_posthoc_verdict_record(record: dict[str, object]) -> None:
    if record.get("schema") != "TASK116_POSTHOC_ADAPTER_VERDICT_V1":
        raise RuntimeError("Task116 verdict schema mismatch")
    if record.get("verdict") != "ARTIFACT_CANDIDATE_VERIFIED":
        raise RuntimeError("Task116 did not accept the adapter as a candidate")
    if record.get("task115_status") != "FAILED / ONE_SHOT_CONSUMED":
        raise RuntimeError("Task116 verdict must preserve Task115's failed consumed state")
    checks = record.get("checks")
    if not isinstance(checks, dict) or checks.get("original_sft_only_completion_receipt") != "ABSENT":
        raise RuntimeError("Task116 verdict does not explicitly attest the missing original receipt")
    downstream = record.get("downstream_authorized")
    if not isinstance(downstream, dict) or any(
        downstream.get(name) is not False
        for name in ("merge", "grpo", "dev40_or_other_evaluation")
    ):
        raise RuntimeError("Task116 verdict must not be treated as downstream authorization")
    artifact = record.get("artifact")
    if not isinstance(artifact, dict):
        raise RuntimeError("Task116 verdict lacks artifact identity")
    if artifact.get("tree_sha256") != ADAPTER_TREE_SHA256:
        raise RuntimeError("Task116 verdict binds a different adapter tree")
    if artifact.get("safetensors_sha256") != ADAPTER_WEIGHTS_SHA256:
        raise RuntimeError("Task116 verdict binds different adapter weights")


def _git_identity() -> dict[str, str]:
    head = subprocess.run(
        ["git", "-C", str(REPO_ROOT), "rev-parse", "HEAD"],
        check=True, capture_output=True, text=True,
    ).stdout.strip()
    status = subprocess.run(
        ["git", "-C", str(REPO_ROOT), "status", "--porcelain=v1", "--untracked-files=all"],
        check=True, capture_output=True, text=True,
    ).stdout
    if status:
        raise RuntimeError("Task117 source checkout is dirty")
    subprocess.run(
        ["git", "-C", str(REPO_ROOT), "merge-base", "--is-ancestor", TASK116_COMMIT, head],
        check=True, capture_output=True,
    )
    return {"commit": head, "status": "clean", "task116_commit_is_ancestor": "true"}


def _available_ram_bytes() -> int:
    for line in Path("/proc/meminfo").read_text(encoding="ascii").splitlines():
        if line.startswith("MemAvailable:"):
            return int(line.split()[1]) * 1024
    raise RuntimeError("MemAvailable is unavailable")


def require_absent_paths(paths: tuple[Path, ...]) -> None:
    for path in paths:
        if path.exists() or path.is_symlink():
            raise FileExistsError(f"Task117 path already exists; refuse overwrite: {path}")


def _validate_task115_markers() -> dict[str, object]:
    markers = {
        "claim": (TASK115_CLAIM, TASK115_CLAIM_SHA256),
        "consumed": (TASK115_CONSUMED, TASK115_CONSUMED_SHA256),
        "run_started": (TASK115_RUN_STARTED, TASK115_RUN_STARTED_SHA256),
        "failure": (TASK115_FAILURE, TASK115_FAILURE_SHA256),
    }
    actual = {name: _require_file(path, digest, f"Task115 {name}")
              for name, (path, digest) in markers.items()}
    if TASK115_COMPLETION.exists() or TASK115_COMPLETION.is_symlink():
        raise RuntimeError("Task115 completion receipt unexpectedly exists; stop for review")
    return {
        "claim_sha256": actual["claim"],
        "consumed_marker_sha256": actual["consumed"],
        "run_started_sha256": actual["run_started"],
        "failure_sha256": actual["failure"],
        "original_completion_receipt": "ABSENT",
        "task115_status": "FAILED / ONE_SHOT_CONSUMED",
    }


def _validate_m0() -> dict[str, object]:
    _require_file(M0_RECEIPT, M0_RECEIPT_SHA256, "frozen M0 receipt")
    receipt = json.loads(M0_RECEIPT.read_text(encoding="utf-8"))
    declared = {row["path"]: (int(row["size_bytes"]), row["sha256"])
                for row in receipt.get("final_files", [])}
    if (len(declared) != EXPECTED_M0_FILE_COUNT
            or receipt.get("final_tree_inventory_sha256") != M0_TREE_SHA256):
        raise RuntimeError("frozen M0 receipt inventory contract mismatch")
    actual_tree, actual_rows = inventory(M0_ROOT)
    actual = {row["path"]: (int(row["size_bytes"]), row["sha256"])
              for row in actual_rows}
    if actual != declared or actual_tree != M0_TREE_SHA256:
        raise RuntimeError("live M0 file tree differs from frozen receipt")
    config_row = next((row for row in actual_rows if row["path"] == "config.json"), None)
    if config_row is None or config_row["sha256"] != M0_CONFIG_SHA256:
        raise RuntimeError("frozen M0 config identity mismatch")
    return {
        "root": str(M0_ROOT), "tree_sha256": actual_tree,
        "receipt_sha256": M0_RECEIPT_SHA256,
        "config_sha256": M0_CONFIG_SHA256,
        "file_count": len(actual_rows),
        "bytes": sum(int(row["size_bytes"]) for row in actual_rows),
    }


def _validate_adapter() -> dict[str, object]:
    tree, rows = inventory(TASK115_ADAPTER_ROOT)
    if tree != ADAPTER_TREE_SHA256 or len(rows) != EXPECTED_ADAPTER_FILE_COUNT:
        raise RuntimeError("live Task115 adapter tree differs from Task116 verdict")
    weight_file = TASK115_ADAPTER_ROOT / "adapter_model.safetensors"
    weight_sha = _require_file(weight_file, ADAPTER_WEIGHTS_SHA256, "adapter safetensors")
    config = json.loads((TASK115_ADAPTER_ROOT / "adapter_config.json").read_text(encoding="utf-8"))
    if (Path(config.get("base_model_name_or_path", "")).resolve() != M0_ROOT.resolve()
            or str(config.get("peft_type", "")).upper() != "LORA"
            or config.get("r") != 8 or config.get("lora_alpha") != 16
            or set(config.get("target_modules", [])) != set(LORA_TARGETS)):
        raise RuntimeError("adapter config does not bind frozen M0 and LoRA r8/alpha16 qkvo")
    return {
        "root": str(TASK115_ADAPTER_ROOT), "tree_sha256": tree,
        "safetensors_sha256": weight_sha,
        "file_count": len(rows), "bytes": sum(int(row["size_bytes"]) for row in rows),
        "lora_r": 8, "lora_alpha": 16, "target_modules": list(LORA_TARGETS),
        "base_model_root": str(M0_ROOT),
    }


def _validate_tokenizers() -> dict[str, object]:
    from transformers import AutoTokenizer

    base = AutoTokenizer.from_pretrained(
        str(M0_ROOT), local_files_only=True, trust_remote_code=False, use_fast=True,
    )
    adapter = AutoTokenizer.from_pretrained(
        str(TASK115_ADAPTER_ROOT), local_files_only=True,
        trust_remote_code=False, use_fast=True,
    )
    checks = {
        "vocab_equal": base.get_vocab() == adapter.get_vocab(),
        "special_tokens_equal": base.special_tokens_map == adapter.special_tokens_map,
        "pad_id_equal": base.pad_token_id == adapter.pad_token_id,
        "eos_id_equal": base.eos_token_id == adapter.eos_token_id,
    }
    if not all(checks.values()):
        raise RuntimeError(f"M0 and adapter tokenizer identities differ: {checks}")
    return {"status": "PASS", "vocab_size": len(base), **checks}


def validate_inputs() -> dict[str, object]:
    if os.environ.get("CUDA_VISIBLE_DEVICES") != "":
        raise RuntimeError("CPU-only gate requires CUDA_VISIBLE_DEVICES to be exactly empty")
    if TASK117_ROOT.exists() or TASK117_ROOT.is_symlink():
        raise FileExistsError(f"Task117 run root already exists; refuse overwrite: {TASK117_ROOT}")
    require_absent_paths((CLAIM_PATH, RUN_STARTED_PATH, FAILURE_PATH, MERGE_RECEIPT_PATH,
                          STAGING_ROOT, OUTPUT_ROOT, LOG_PATH))
    if not TASK117_ROOT.parent.is_dir() or not os.access(TASK117_ROOT.parent, os.W_OK):
        raise PermissionError("Task117 root parent is not an existing writable directory")

    git = _git_identity()
    verdict_sha = _require_file(
        TASK116_VERDICT_PATH, TASK116_VERDICT_SHA256, "Task116 post-hoc verdict",
    )
    verdict = json.loads(TASK116_VERDICT_PATH.read_text(encoding="utf-8"))
    validate_posthoc_verdict_record(verdict)
    task115 = _validate_task115_markers()
    m0 = _validate_m0()
    adapter = _validate_adapter()
    tokenizer = _validate_tokenizers()

    import torch
    import transformers
    import peft
    import safetensors

    versions = {
        "python": sys.version.split()[0],
        "torch": torch.__version__,
        "transformers": transformers.__version__,
        "peft": importlib.metadata.version("peft"),
        "safetensors": safetensors.__version__,
        "torch_module": str(Path(torch.__file__).resolve()),
        "transformers_module": str(Path(transformers.__file__).resolve()),
        "peft_module": str(Path(peft.__file__).resolve()),
    }
    if not sys.version.startswith("3.12."):
        raise RuntimeError(f"unexpected fixed Python version: {versions['python']}")
    if not torch.__version__.startswith("2.7.0") or transformers.__version__ != "4.53.0":
        raise RuntimeError(f"fixed runtime version mismatch: {versions}")
    if importlib.metadata.version("peft") != "0.15.2" or safetensors.__version__ != "0.5.3":
        raise RuntimeError(f"fixed PEFT/safetensors version mismatch: {versions}")
    if torch.cuda.is_initialized() or torch.cuda.is_available():
        raise RuntimeError("CUDA became available/initialized despite CPU-only visibility")

    usage = __import__("shutil").disk_usage(TASK117_ROOT.parent)
    available_ram = _available_ram_bytes()
    projected_free = usage.free - DISK_RESERVATION_BYTES
    if projected_free < MIN_PROJECTED_FREE_BYTES or available_ram < MIN_AVAILABLE_RAM_BYTES:
        raise RuntimeError(
            "CPU merge resource gate failed: "
            f"free={usage.free}, projected_free={projected_free}, available_ram={available_ram}"
        )
    if not os.access(TASK117_ROOT.parent, os.W_OK | os.X_OK):
        raise PermissionError("Task117 output parent lacks write/search permission")

    return {
        "status": "PRECLAIM_PASS",
        "schema": SCHEMA,
        "source": git,
        "task116": {
            "commit": TASK116_COMMIT, "verdict_sha256": verdict_sha,
            "verdict": "ARTIFACT_CANDIDATE_VERIFIED",
        },
        "task115": task115,
        "m0": m0,
        "adapter": adapter,
        "tokenizer": tokenizer,
        "runtime": versions,
        "resources": {
            "cuda_visible_devices": "", "cuda_available": False,
            "cuda_initialized": False,
            "disk_free_bytes": usage.free,
            "disk_reservation_bytes": DISK_RESERVATION_BYTES,
            "projected_free_bytes": projected_free,
            "minimum_projected_free_bytes": MIN_PROJECTED_FREE_BYTES,
            "available_ram_bytes": available_ram,
            "minimum_available_ram_bytes": MIN_AVAILABLE_RAM_BYTES,
            "output_parent_writable": True,
        },
        "paths": {
            "task117_root": str(TASK117_ROOT), "claim": str(CLAIM_PATH),
            "run_started": str(RUN_STARTED_PATH), "failure": str(FAILURE_PATH),
            "staging": str(STAGING_ROOT), "output": str(OUTPUT_ROOT),
            "merge_receipt": str(MERGE_RECEIPT_PATH), "log": str(LOG_PATH),
            "all_absent": True,
        },
        "operations_before_claim": {
            "model_loads": 0, "adapter_loads": 0, "forward": 0,
            "merge": 0, "generation": 0, "evaluation": 0,
        },
    }


def _write_json_exclusive(path: Path, value: dict[str, object]) -> str:
    path.parent.mkdir(parents=True, exist_ok=True)
    data = (json.dumps(value, sort_keys=True, indent=2) + "\n").encode("utf-8")
    fd, temporary = tempfile.mkstemp(prefix=f".{path.name}.", dir=path.parent)
    try:
        with os.fdopen(fd, "wb") as stream:
            stream.write(data)
            stream.flush()
            os.fsync(stream.fileno())
        os.link(temporary, path)
        dir_fd = os.open(path.parent, os.O_RDONLY)
        try:
            os.fsync(dir_fd)
        finally:
            os.close(dir_fd)
    finally:
        try:
            os.unlink(temporary)
        except FileNotFoundError:
            pass
    return hashlib.sha256(data).hexdigest()


class _EventLog:
    def __init__(self, path: Path):
        self._stream = path.open("x", encoding="utf-8")

    def emit(self, event: str, **fields: object) -> None:
        row = {"time_utc": dt.datetime.now(dt.timezone.utc).isoformat(),
               "event": event, **fields}
        data = json.dumps(row, sort_keys=True, ensure_ascii=False)
        self._stream.write(data + "\n")
        self._stream.flush()
        os.fsync(self._stream.fileno())
        print(data, flush=True)

    def close(self) -> None:
        self._stream.close()


def _target_weight_snapshot(model: object) -> dict[str, object]:
    snapshot: dict[str, object] = {}
    suffixes = tuple(f".{module}.weight" for module in LORA_TARGETS)
    for name, parameter in model.named_parameters():
        if name.endswith(suffixes):
            snapshot[name] = parameter.detach().cpu().clone()
    return snapshot


def merge_loaded_model_cpu(base_model: object, adapter_root: Path) -> tuple[object, dict[str, int]]:
    """Attach and safely merge a PEFT adapter into an already-loaded CPU model."""
    import torch
    from peft import PeftModel

    if torch.cuda.is_initialized() or torch.cuda.is_available():
        raise RuntimeError("refusing merge when CUDA is available or initialized")
    if any(parameter.device.type != "cpu" for parameter in base_model.parameters()):
        raise RuntimeError("base model contains a non-CPU parameter")
    before = _target_weight_snapshot(base_model)
    if not before:
        raise RuntimeError("no q/k/v/o target weights found in base model")
    checked_tensors = len(before)
    peft_model = PeftModel.from_pretrained(
        base_model, str(adapter_root), is_trainable=False, local_files_only=True,
    )
    merged_model = peft_model.merge_and_unload(safe_merge=True)
    if torch.cuda.is_initialized() or torch.cuda.is_available():
        raise RuntimeError("CUDA became available/initialized during CPU merge")
    current = dict(merged_model.named_parameters())
    changed_tensors = 0
    changed_elements = 0
    for name, old in before.items():
        if name not in current:
            raise RuntimeError(f"target weight missing after merge: {name}")
        value = current[name].detach().cpu()
        if value.device.type != "cpu" or not torch.isfinite(value).all().item():
            raise RuntimeError(f"merged target weight is non-finite or non-CPU: {name}")
        changed = int(torch.count_nonzero(value != old).item())
        if changed:
            changed_tensors += 1
            changed_elements += changed
    if changed_tensors == 0 or changed_elements == 0:
        raise RuntimeError("merged q/k/v/o weights are bytewise unchanged from M0")
    del before
    return merged_model, {
        "target_weight_tensors_checked": checked_tensors,
        "target_weight_tensors_changed": changed_tensors,
        "target_weight_elements_changed": changed_elements,
    }


def validate_safetensors_tree(root: Path) -> dict[str, object]:
    import torch
    from safetensors import safe_open

    files = sorted(root.rglob("*.safetensors"))
    if not files:
        raise RuntimeError("model tree contains no safetensors files")
    tensor_count = 0
    element_count = 0
    dtype_counts: dict[str, int] = {}
    for file_path in files:
        if file_path.is_symlink():
            raise RuntimeError(f"safetensors symlink is forbidden: {file_path}")
        with safe_open(str(file_path), framework="pt", device="cpu") as handle:
            for key in handle.keys():
                tensor = handle.get_tensor(key)
                if tensor.numel() == 0 or not torch.isfinite(tensor).all().item():
                    raise RuntimeError(f"empty or non-finite saved tensor: {file_path}:{key}")
                tensor_count += 1
                element_count += tensor.numel()
                dtype_name = str(tensor.dtype)
                dtype_counts[dtype_name] = dtype_counts.get(dtype_name, 0) + 1
                del tensor
    if tensor_count == 0:
        raise RuntimeError("model safetensors inventory is empty")
    return {
        "status": "PASS", "files": len(files), "tensor_count": tensor_count,
        "element_count": element_count, "dtype_counts": dtype_counts,
        "all_nonempty_finite": True,
    }


def _check_tokenizer_compatibility(tokenizer: object, m0_root: Path) -> dict[str, object]:
    from transformers import AutoTokenizer

    base = AutoTokenizer.from_pretrained(
        str(m0_root), local_files_only=True, trust_remote_code=False, use_fast=True,
    )
    checks = {
        "vocab_equal": base.get_vocab() == tokenizer.get_vocab(),
        "special_tokens_equal": base.special_tokens_map == tokenizer.special_tokens_map,
        "pad_id_equal": base.pad_token_id == tokenizer.pad_token_id,
        "eos_id_equal": base.eos_token_id == tokenizer.eos_token_id,
    }
    if not all(checks.values()):
        raise RuntimeError(f"merged tokenizer differs from M0: {checks}")
    return {"status": "PASS", "vocab_size": len(tokenizer), **checks}


def _run_merge(preflight: dict[str, object]) -> int:
    import torch
    from transformers import AutoConfig, AutoModelForCausalLM, AutoTokenizer

    claim = {
        "schema": SCHEMA,
        "claim_id": f"TASK117-POSTHOC-MERGE-{uuid.uuid4().hex}",
        "status": "CLAIM_CONSUMED",
        "source_commit": preflight["source"]["commit"],
        "runner_sha256": sha256_file(Path(__file__).resolve()),
        "task116_commit": TASK116_COMMIT,
        "task116_verdict_sha256": TASK116_VERDICT_SHA256,
        "task116_verdict": "ARTIFACT_CANDIDATE_VERIFIED",
        "task115_status": "FAILED / ONE_SHOT_CONSUMED",
        "task115_claim_sha256": TASK115_CLAIM_SHA256,
        "task115_consumed_marker_sha256": TASK115_CONSUMED_SHA256,
        "task115_failure_sha256": TASK115_FAILURE_SHA256,
        "task115_original_completion_receipt": "ABSENT",
        "source_adapter_root": str(TASK115_ADAPTER_ROOT),
        "adapter_tree_sha256": ADAPTER_TREE_SHA256,
        "adapter_weights_sha256": ADAPTER_WEIGHTS_SHA256,
        "m0_root": str(M0_ROOT), "m0_tree_sha256": M0_TREE_SHA256,
        "m0_receipt_sha256": M0_RECEIPT_SHA256,
        "output_root": str(OUTPUT_ROOT), "staging_root": str(STAGING_ROOT),
        "merge_receipt_path": str(MERGE_RECEIPT_PATH),
        "cuda_visible_devices": "", "cuda_initialized": False,
        "model_loads": 0, "adapter_loads": 0, "merge_operations": 0,
        "forward_calls": 0, "generation_calls": 0,
        "grpo_updates": 0, "evaluations": 0,
        "retry_allowed": False, "resume_allowed": False,
        "created_at_utc": dt.datetime.now(dt.timezone.utc).isoformat(),
        "resource_preflight": preflight["resources"],
    }

    # Once this exclusive claim is durable, every subsequent failure consumes the one shot.
    TASK117_ROOT.mkdir(mode=0o700, parents=False, exist_ok=False)
    (TASK117_ROOT / "status").mkdir(mode=0o700)
    (TASK117_ROOT / "evidence").mkdir(mode=0o700)
    claim_sha = _write_json_exclusive(CLAIM_PATH, claim)
    log: _EventLog | None = None
    stage = "run_started"
    completed = False
    try:
        log = _EventLog(LOG_PATH)
        log.emit("claim_consumed", claim_id=claim["claim_id"], claim_sha256=claim_sha,
                 retry_allowed=False, resume_allowed=False)
        _write_json_exclusive(RUN_STARTED_PATH, {
            "schema": "TASK117_RUN_STARTED_V1", "status": "TASK117_RUN_STARTED",
            "claim_sha256": claim_sha, "source_commit": claim["source_commit"],
            "runner_sha256": claim["runner_sha256"],
            "cuda_visible_devices": "", "model_loads_before_start": 0,
            "started_at_utc": dt.datetime.now(dt.timezone.utc).isoformat(),
        })
        _write_json_exclusive(TASK117_ROOT / "evidence/TASK117_PREFLIGHT.json", preflight)
        stage = "load_base"
        log.emit("stage_started", stage=stage, model_loads=0, cuda_visible_devices="")
        torch.backends.cuda.matmul.allow_tf32 = False
        base_model = AutoModelForCausalLM.from_pretrained(
            str(M0_ROOT), local_files_only=True, trust_remote_code=False,
            torch_dtype=torch.bfloat16, low_cpu_mem_usage=True,
            device_map={"": "cpu"},
        )
        if torch.cuda.is_initialized() or torch.cuda.is_available():
            raise RuntimeError("CUDA is not permitted for Task117")
        if any(parameter.device.type != "cpu" for parameter in base_model.parameters()):
            raise RuntimeError("loaded M0 contains a non-CPU parameter")
        base_config = AutoConfig.from_pretrained(
            str(M0_ROOT), local_files_only=True, trust_remote_code=False,
        )
        if base_config.model_type != "qwen3" or base_config.num_hidden_layers != EXPECTED_QWEN3_LAYERS:
            raise RuntimeError("loaded model config is not the frozen Qwen3-8B architecture")
        stage = "load_adapter_and_merge"
        log.emit("stage_started", stage=stage)
        merged_model, weight_delta = merge_loaded_model_cpu(base_model, TASK115_ADAPTER_ROOT)
        if torch.cuda.is_initialized() or torch.cuda.is_available():
            raise RuntimeError("CUDA is not permitted for Task117")
        log.emit("safe_merge_complete", **weight_delta, merge_operations=1,
                 forward_calls=0, generation_calls=0)

        stage = "load_tokenizer"
        tokenizer = AutoTokenizer.from_pretrained(
            str(TASK115_ADAPTER_ROOT), local_files_only=True,
            trust_remote_code=False, use_fast=True,
        )
        token_check = _check_tokenizer_compatibility(tokenizer, M0_ROOT)
        stage = "save_staging_model"
        (TASK117_ROOT / ".staging").mkdir(mode=0o700)
        STAGING_ROOT.mkdir(mode=0o700, exist_ok=False)
        merged_model.save_pretrained(
            str(STAGING_ROOT), safe_serialization=True, max_shard_size="5GB",
        )
        tokenizer.save_pretrained(STAGING_ROOT)
        AutoConfig.from_pretrained(
            str(STAGING_ROOT), local_files_only=True, trust_remote_code=False,
        )
        if torch.cuda.is_initialized() or torch.cuda.is_available():
            raise RuntimeError("CUDA is not permitted for Task117")
        staged_tree_sha, staged_files = inventory(STAGING_ROOT)
        if not staged_files or not any(row["path"].endswith(".safetensors") for row in staged_files):
            raise RuntimeError("staged merged model has no safetensors weights")
        staged_tensor_audit = validate_safetensors_tree(STAGING_ROOT)

        stage = "cpu_reload_check"
        del merged_model, base_model
        gc.collect()
        reloaded = AutoModelForCausalLM.from_pretrained(
            str(STAGING_ROOT), local_files_only=True, trust_remote_code=False,
            torch_dtype=torch.bfloat16, low_cpu_mem_usage=True,
            device_map={"": "cpu"},
        )
        if any(parameter.device.type != "cpu" for parameter in reloaded.parameters()):
            raise RuntimeError("reloaded merged model contains a non-CPU parameter")
        reloaded_config = AutoConfig.from_pretrained(
            str(STAGING_ROOT), local_files_only=True, trust_remote_code=False,
        )
        if reloaded_config.model_type != "qwen3" or reloaded_config.num_hidden_layers != EXPECTED_QWEN3_LAYERS:
            raise RuntimeError("reloaded model config mismatch")
        reloaded_tokenizer = AutoTokenizer.from_pretrained(
            str(STAGING_ROOT), local_files_only=True,
            trust_remote_code=False, use_fast=True,
        )
        persisted_token_check = _check_tokenizer_compatibility(reloaded_tokenizer, M0_ROOT)
        del reloaded, reloaded_tokenizer, tokenizer
        gc.collect()
        if torch.cuda.is_initialized() or torch.cuda.is_available():
            raise RuntimeError("CUDA is not permitted for Task117")
        log.emit("cpu_reload_complete", model_class="Qwen3ForCausalLM",
                 tokenizer_status=persisted_token_check["status"],
                 forward_calls=0, generation_calls=0)

        stage = "verify_input_immutability"
        m0_after = _validate_m0()
        adapter_after = _validate_adapter()
        task115_after = _validate_task115_markers()
        if (m0_after["tree_sha256"] != M0_TREE_SHA256
                or adapter_after["tree_sha256"] != ADAPTER_TREE_SHA256
                or task115_after["task115_status"] != "FAILED / ONE_SHOT_CONSUMED"):
            raise RuntimeError("an immutable input changed during Task117")

        stage = "publish_output"
        (TASK117_ROOT / "models").mkdir(mode=0o700)
        os.rename(STAGING_ROOT, OUTPUT_ROOT)
        parent_fd = os.open(OUTPUT_ROOT.parent, os.O_RDONLY)
        try:
            os.fsync(parent_fd)
        finally:
            os.close(parent_fd)
        final_tree_sha, final_files = inventory(OUTPUT_ROOT)
        if final_tree_sha != staged_tree_sha or final_files != staged_files:
            raise RuntimeError("final model tree changed during atomic publication")

        stage = "write_merge_receipt"
        receipt = {
            "schema": "TASK117_POSTHOC_MERGE_RECEIPT_V1",
            "status": "POSTHOC_CPU_MERGE_COMPLETE",
            "model_name": "M2_POSTHOC_CANDIDATE",
            "claim_sha256": claim_sha,
            "source_commit": claim["source_commit"],
            "runner_sha256": claim["runner_sha256"],
            "task115_status": "FAILED / ONE_SHOT_CONSUMED",
            "task115_original_completion_receipt": "ABSENT",
            "task115_claim_sha256": TASK115_CLAIM_SHA256,
            "task115_consumed_marker_sha256": TASK115_CONSUMED_SHA256,
            "task115_failure_sha256": TASK115_FAILURE_SHA256,
            "task116_verdict": "ARTIFACT_CANDIDATE_VERIFIED",
            "task116_commit": TASK116_COMMIT,
            "task116_verdict_sha256": TASK116_VERDICT_SHA256,
            "m0_root": str(M0_ROOT), "m0_tree_sha256": M0_TREE_SHA256,
            "m0_receipt_sha256": M0_RECEIPT_SHA256,
            "adapter_root": str(TASK115_ADAPTER_ROOT),
            "adapter_tree_sha256": ADAPTER_TREE_SHA256,
            "adapter_weights_sha256": ADAPTER_WEIGHTS_SHA256,
            "merged_model_root": str(OUTPUT_ROOT),
            "merged_tree_sha256": final_tree_sha,
            "merged_files": final_files,
            "merged_safetensors_audit": staged_tensor_audit,
            "target_weight_delta": weight_delta,
            "tokenizer": {"before_save": token_check,
                          "after_cpu_reload": persisted_token_check},
            "runtime": preflight["runtime"],
            "operations": {
                "model_loads": 2, "adapter_loads": 1, "merge_operations": 1,
                "forward_calls": 0, "generation_calls": 0,
                "grpo_updates": 0, "evaluations": 0,
                "cuda_available": False, "cuda_initialized": False,
            },
            "completed_at_utc": dt.datetime.now(dt.timezone.utc).isoformat(),
        }
        receipt_sha = _write_json_exclusive(MERGE_RECEIPT_PATH, receipt)
        completed = True
        try:
            log.emit("posthoc_cpu_merge_complete", receipt_sha256=receipt_sha,
                     merged_tree_sha256=final_tree_sha, operations=receipt["operations"])
        except Exception:
            pass
        return 0
    except Exception as exc:
        if completed:
            return 0
        failure = {
            "schema": "TASK117_FAILURE_V1",
            "status": "FAILED_ONE_SHOT_CONSUMED",
            "claim_sha256": claim_sha,
            "failed_stage": stage,
            "exception_type": type(exc).__name__,
            "error": str(exc),
            "retry_allowed": False, "resume_allowed": False,
            "failed_at_utc": dt.datetime.now(dt.timezone.utc).isoformat(),
        }
        try:
            if log is not None:
                log.emit("merge_failed", **failure)
            _write_json_exclusive(FAILURE_PATH, failure)
        finally:
            if log is not None:
                log.close()
        return 1
    finally:
        if log is not None:
            try:
                log.close()
            except Exception:
                pass


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--mode", choices=("preflight", "execute"), required=True)
    args = parser.parse_args(argv)
    try:
        preflight = validate_inputs()
        if args.mode == "preflight":
            print(json.dumps(preflight, sort_keys=True), flush=True)
            return 0
        return _run_merge(preflight)
    except Exception as exc:
        print(json.dumps({
            "status": "PRECLAIM_BLOCKED", "exception_type": type(exc).__name__,
            "error": str(exc), "claim_created": False,
            "model_loads": 0, "adapter_loads": 0, "merge_operations": 0,
        }, sort_keys=True), file=sys.stderr, flush=True)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
