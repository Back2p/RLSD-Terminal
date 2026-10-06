#!/usr/bin/env python3
"""Paired R3 BASE/SFT endpoint wrapper around the frozen N20 evaluator core."""

from __future__ import annotations

import argparse
import hashlib
import importlib.util
import json
import os
from pathlib import Path
import re
import subprocess
import sys
import types
from typing import Any

REPO_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO_ROOT / "src"))

from terminal_rlsd.r3_sft import GENERATION_MODE, serialize_inference_prefix  # noqa: E402
import r3_train_sft_protocol192  # noqa: E402

N20_ROOT = Path(
    "/mnt/data/ywj/formal_v23_monday_n36_pilot_20260926/recovery/post_incident_n20_20260927/"
    "training/seed17_n20_controlled_20260927"
)
R3_ROOT = Path("/mnt/data/ywj/experiments/r3_text_reconstructed_n20_20261002")
DATA_DIR = R3_ROOT / "data"
TRAIN_MANIFEST = DATA_DIR / "training_manifest.json"
PAIRED_MANIFEST = REPO_ROOT / "docs/evidence/r3_text_reconstructed_20261002/manifests/paired_n20_endpoint_manifest.json"
MODEL_INVENTORY = REPO_ROOT / "docs/evidence/r3_text_reconstructed_20261002/manifests/qwen3_8b_model_inventory.json"
STATUS_DIR = R3_ROOT / "status"
BASE_RUN = R3_ROOT / "runs/endpoint_base_seed17_eval40"
SFT_TRAIN_RUN = R3_ROOT / "runs/sft_seed17_3epoch"
SFT_RUN = R3_ROOT / "runs/endpoint_sft_u15_seed17_eval40"
TASK03_RUNTIME = REPO_ROOT / "docs/evidence/formal_v23_weekly_task03_grpo_length_20260928_build04/runtime"
TASK03_CORE = TASK03_RUNTIME / "task03_eval.py"
FROZEN_ADAPTER_DIR = TASK03_RUNTIME
FROZEN_OVERLAY = TASK03_RUNTIME / "terminal_overlay"
PARQUET = N20_ROOT / "data/train20_seed17.parquet"
EXPECTED_PARQUET_SHA256 = "bc060010aeefc86fb64609bcfaf927e63bffa7558fb3ce7dd6f6c5fb908161ff"
BASE_MODEL = r3_train_sft_protocol192.MODEL_DIR
MAX_INPUT_TOKENS = 36608
MAX_GENERATE_TOKENS_PER_TURN = 4096
MAX_TURNS = 8
MAX_OUTPUT_CHARS = 20000
DISK_GUARD_BYTES = 1_100_000_000_000
DISK_RESERVE_BYTES = 50_000_000_000
EXPECTED_GPU_COUNT = 8
MAX_IDLE_GPU_UTILIZATION = 5
RELATED_PROCESS_RE = re.compile(r"(?i)(task03_grpo|task04_lr|task04_|r3_train_sft_protocol192\.py\s+--run|r3_eval_endpoint_protocol192\.py\s+--run-eval)")
R3_SCOPE = "R3_TEXT_RECONSTRUCTED_N20_IN_POOL_PAIRED_ENDPOINT"
EXTRA_INFO_ALLOWLIST = (
    "task_id",
    "task_instruction",
    "sif_path",
    "sif_sha256",
    "tests_path",
    "apptainer_path",
    "source_commit",
    "source_path",
    "task_tree_sha256",
    "agent_timeout_sec",
    "verifier_timeout_sec",
    "instance_binds",
    "instance_environment",
)


def sha_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(4 * 1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def write_new(path: Path, payload: dict[str, Any]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    raw = (json.dumps(payload, sort_keys=True, indent=2, ensure_ascii=False) + "\n").encode()
    fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o644)
    with os.fdopen(fd, "wb") as handle:
        handle.write(raw)
        handle.flush()
        os.fsync(handle.fileno())
    dir_fd = os.open(path.parent, os.O_RDONLY)
    try:
        os.fsync(dir_fd)
    finally:
        os.close(dir_fd)


def ensure_safe_output_scaffolding(r3_root: Path, run_dir: Path, status_dir: Path) -> None:
    """Create only the two expected parents; never create or reuse a run root."""
    if r3_root.is_symlink() or not r3_root.is_dir():
        raise RuntimeError(f"R3 execution root must be an existing ordinary directory: {r3_root}")
    if run_dir.parent.parent != r3_root or status_dir.parent != r3_root:
        raise RuntimeError("R3 output scaffolding paths must be direct children of the frozen execution root")
    for directory in (run_dir.parent, status_dir):
        if directory.is_symlink():
            raise RuntimeError(f"R3 output parent must not be a symlink: {directory}")
        if directory.exists():
            if not directory.is_dir():
                raise RuntimeError(f"R3 output parent is not a directory: {directory}")
        else:
            directory.mkdir(mode=0o755)
            parent_fd = os.open(directory.parent, os.O_RDONLY)
            try:
                os.fsync(parent_fd)
            finally:
                os.close(parent_fd)
    if run_dir.exists() or run_dir.is_symlink():
        raise FileExistsError(f"R3 endpoint output already exists; no retry/resume: {run_dir}")


def validate_generation_contract(evaluation: dict[str, Any]) -> None:
    expected_sampling = {
        "temperature": 0,
        "top_p": 1,
        "top_k": -1,
        "min_p": 0,
        "stop": ["</command>", "</action>"],
        "include_stop_str_in_output": True,
    }
    if evaluation.get("horizon_turns") != MAX_TURNS:
        raise RuntimeError("R3 frozen endpoint horizon differs from H8")
    if evaluation.get("max_input_tokens") != MAX_INPUT_TOKENS:
        raise RuntimeError("R3 frozen endpoint context budget differs from 36,608 tokens")
    if evaluation.get("max_generate_tokens_per_turn") != MAX_GENERATE_TOKENS_PER_TURN:
        raise RuntimeError("R3 frozen per-turn generation budget differs from 4,096 tokens")
    if evaluation.get("generation_sampling") != expected_sampling:
        raise RuntimeError("R3 frozen generation sampling settings differ from exact N20 values")
    if evaluation.get("environment", {}).get("max_output_length") != MAX_OUTPUT_CHARS:
        raise RuntimeError("R3 frozen environment output cap differs from 20,000 characters")


def validate_reserved_run_roots(condition: str) -> None:
    if condition == "BASE":
        reserved = (BASE_RUN, SFT_TRAIN_RUN, SFT_RUN)
    elif condition == "SFT":
        reserved = (SFT_RUN,)
    else:
        raise ValueError(f"unknown R3 endpoint condition: {condition}")
    present = [str(path) for path in reserved if path.exists() or path.is_symlink()]
    if present:
        raise FileExistsError(f"reserved R3 run roots already exist; no retry/resume: {present}")


def validate_completed_endpoint(
    condition_label: str,
    paired_manifest_sha256: str,
    model_config_sha256: str,
    runtime_identity: dict[str, Any],
    run_dir: Path,
) -> dict[str, Any]:
    summary_path = run_dir / "summary.json"
    results_path = run_dir / "trajectories.jsonl"
    outputs_path = run_dir / "assistant_outputs.jsonl"
    if any(not path.is_file() or path.is_symlink() for path in (summary_path, results_path, outputs_path)):
        raise RuntimeError("R3 endpoint final summary/result/output files are missing or unsafe")
    summary = json.loads(summary_path.read_text(encoding="utf-8"))
    all_results = [json.loads(line) for line in results_path.read_text(encoding="utf-8").splitlines() if line]
    all_outputs = [json.loads(line) for line in outputs_path.read_text(encoding="utf-8").splitlines() if line]
    if any(row != {"event": "file_created"} for row in all_results if "task_id" not in row):
        raise RuntimeError("R3 endpoint result log contains an unexpected non-canonical row")
    if any(row != {"event": "file_created"} for row in all_outputs if "task_id" not in row):
        raise RuntimeError("R3 endpoint output log contains an unexpected non-generation row")
    results = [row for row in all_results if "task_id" in row]
    outputs = [row for row in all_outputs if "task_id" in row]
    if type(summary.get("model_calls")) is not int or len(results) != 40 or len(outputs) != summary.get("model_calls"):
        raise RuntimeError("R3 endpoint canonical trajectory or generation-output count mismatch")
    expected_identity = [
        (
            int(entry["n20_task_order"]),
            str(entry["task_id"]),
            int(entry["eval_slot"]),
            int(entry["eval_seed"]),
        )
        for entry in json.loads(PAIRED_MANIFEST.read_text(encoding="utf-8"))["entries"]
    ]
    observed_identity = [
        (
            int(row.get("n20_task_order", -1)),
            str(row.get("task_id", "")),
            int(row.get("eval_slot", -1)),
            int(row.get("eval_seed", -1)),
        )
        for row in results
    ]
    if observed_identity != expected_identity or len(set(observed_identity)) != 40:
        raise RuntimeError("R3 endpoint result rows do not match the frozen ordered 40-key manifest")
    if any(
        row.get("condition") != condition_label
        or type(row.get("n20_task_order")) is not int
        or type(row.get("reward")) is not int
        or row.get("reward") not in (0, 1)
        or row.get("runtime_failure_count") != 0
        or not isinstance(row.get("turns"), list)
        or [turn.get("turn_index") for turn in row.get("turns", [])] != list(range(len(row.get("turns", []))))
        or row.get("target_model_generation_requests") != len(row.get("turns", []))
        for row in results
    ):
        raise RuntimeError("R3 endpoint trajectory row violates the canonical result contract")
    output_identity = []
    for output in outputs:
        if set(output) != {
            "task_id",
            "eval_slot",
            "eval_seed",
            "turn_index",
            "raw_assistant_text",
            "raw_assistant_sha256",
            "generated_token_count",
            "finish_reason",
        }:
            raise RuntimeError("R3 assistant-output row has a missing or unapproved field")
        raw_text = output["raw_assistant_text"]
        if not isinstance(raw_text, str) or hashlib.sha256(raw_text.encode("utf-8")).hexdigest() != output["raw_assistant_sha256"]:
            raise RuntimeError("R3 assistant-output bytes do not match their frozen row hash")
        if type(output["generated_token_count"]) is not int or output["generated_token_count"] < 0:
            raise RuntimeError("R3 assistant-output token count is invalid")
        if output["finish_reason"] is not None and not isinstance(output["finish_reason"], str):
            raise RuntimeError("R3 assistant-output finish reason is invalid")
        output_identity.append(
            (
                str(output["task_id"]),
                int(output["eval_slot"]),
                int(output["eval_seed"]),
                int(output["turn_index"]),
                output["generated_token_count"],
                output["finish_reason"],
            )
        )
    observed_turn_identity = [
        (
            str(row["task_id"]),
            int(row["eval_slot"]),
            int(row["eval_seed"]),
            int(turn["turn_index"]),
            int(turn["generated_token_count"]),
            turn["finish_reason"],
        )
        for row in results
        for turn in row["turns"]
    ]
    if output_identity != observed_turn_identity:
        raise RuntimeError("R3 assistant outputs do not align exactly with canonical trajectory turns")
    success_count = sum(int(row["reward"]) for row in results)
    request_count = sum(int(row["target_model_generation_requests"]) for row in results)
    parser_failures = sum(int(row.get("parser_failure_count", 0)) for row in results)
    timeouts = sum(int(row.get("timeout_count", 0)) for row in results)
    mean_turns = sum(len(row["turns"]) for row in results) / 40
    if (
        summary.get("status") != f"{condition_label}_EVAL_COMPLETE"
        or summary.get("condition") != condition_label
        or summary.get("scope") != R3_SCOPE
        or summary.get("evaluation_manifest_sha256") != paired_manifest_sha256
        or summary.get("model_config_sha256") != model_config_sha256
        or summary.get("completed_trajectories") != 40
        or summary.get("target_trajectories") != 40
        or summary.get("success_count") != success_count
        or abs(float(summary.get("success_rate", -1)) - success_count / 40) > 1e-12
        or summary.get("model_calls") != request_count
        or not 40 <= request_count <= 40 * MAX_TURNS
        or summary.get("parser_failure_count") != parser_failures
        or summary.get("timeout_count") != timeouts
        or abs(float(summary.get("mean_turns", -1)) - mean_turns) > 1e-12
        or summary.get("runtime_failure_count") != 0
        or summary.get("optimizer_updates") != 0
        or summary.get("critic_calls") != 0
        or summary.get("teacher_forwards") != 0
        or summary.get("blind_evaluation_trajectories") != 0
        or summary.get("formal_evaluation_trajectories") != 0
        or summary.get("terminal_bench_trajectories") != 0
    ):
        raise RuntimeError("R3 endpoint summary does not certify the paired 40-key zero-training evaluation")
    return {
        "status": "R3_PAIRED_ENDPOINT_40_OF_40_VALIDATED",
        "condition": condition_label,
        "paired_manifest_sha256": paired_manifest_sha256,
        "runtime_identity": runtime_identity,
        "summary_sha256": sha_file(summary_path),
        "trajectories_sha256": sha_file(results_path),
        "assistant_outputs_sha256": sha_file(outputs_path),
        "success_count": success_count,
        "target_trajectories": 40,
        "model_calls": request_count,
        "parser_failure_count": parser_failures,
        "timeout_count": timeouts,
        "mean_turns": mean_turns,
        "optimizer_updates": 0,
        "critic_calls": 0,
        "teacher_forwards": 0,
        "runtime_failure_count": 0,
        "blind_evaluation_trajectories": 0,
        "formal_evaluation_trajectories": 0,
        "terminal_bench_trajectories": 0,
    }


def live_host_audit(expected_run_dir: Path) -> dict[str, Any]:
    related = []
    for entry in Path("/proc").iterdir():
        if not entry.name.isdigit():
            continue
        pid = int(entry.name)
        try:
            command = (entry / "cmdline").read_bytes().replace(b"\0", b" ").decode("utf-8", "replace").strip()
        except (FileNotFoundError, PermissionError, ProcessLookupError):
            continue
        if pid != os.getpid() and RELATED_PROCESS_RE.search(command):
            related.append({"pid": pid, "command": command[:1200]})
    if related:
        raise RuntimeError(f"related TASK03/TASK04/R3 process already exists: {related}")
    gpu_result = subprocess.run(
        ["nvidia-smi", "--query-gpu=index,memory.used,utilization.gpu", "--format=csv,noheader,nounits"],
        check=True,
        capture_output=True,
        text=True,
        timeout=15,
    )
    gpus = []
    for line in gpu_result.stdout.splitlines():
        parts = [part.strip() for part in line.split(",")]
        if len(parts) != 3:
            raise RuntimeError(f"unparseable nvidia-smi row: {line!r}")
        gpus.append({"index": int(parts[0]), "memory_used_mib": int(parts[1]), "utilization_percent": int(parts[2])})
    if len(gpus) != EXPECTED_GPU_COUNT or any(
        item["memory_used_mib"] != 0 or item["utilization_percent"] > MAX_IDLE_GPU_UTILIZATION for item in gpus
    ):
        raise RuntimeError(f"R3 endpoint GPU idle gate failed: {gpus}")
    import shutil

    disk = shutil.disk_usage("/mnt/data")
    projected = disk.free - DISK_RESERVE_BYTES
    if projected < DISK_GUARD_BYTES:
        raise RuntimeError(
            f"R3 endpoint disk gate failed: free={disk.free}, reserve={DISK_RESERVE_BYTES}, projected={projected}"
        )
    if expected_run_dir.exists():
        raise FileExistsError(f"R3 endpoint output exists; refusing retry/resume: {expected_run_dir}")
    return {
        "host": __import__("socket").gethostname(),
        "related_processes": related,
        "gpus": gpus,
        "gpu_idle": True,
        "disk_free_bytes": disk.free,
        "disk_reserve_bytes": DISK_RESERVE_BYTES,
        "disk_projected_free_bytes": projected,
        "disk_guard_bytes": DISK_GUARD_BYTES,
        "output_root_absent": True,
    }


def load_core(bindings: dict[str, str]):
    expected = {
        "task03_core_evaluator_sha256": sha_file(TASK03_CORE),
        "endpoint_manifest_builder_sha256": sha_file(REPO_ROOT / "scripts/r3_freeze_endpoint_manifest.py"),
        "task03_n20_adapter_sha256": sha_file(FROZEN_ADAPTER_DIR / "n20_termigen_adapter.py"),
        "task03_termigen_env_sha256": sha_file(FROZEN_OVERLAY / "terminal_rlsd/termigen_env.py"),
        "task03_termigen_skyrl_env_sha256": sha_file(FROZEN_OVERLAY / "terminal_rlsd/termigen_skyrl_env.py"),
    }
    for key, value in expected.items():
        if bindings.get(key) != value:
            raise RuntimeError(f"frozen R3 evaluation runtime binding changed: {key}")
    if bindings.get("evaluator_wrapper_sha256") != sha_file(Path(__file__).resolve()):
        raise RuntimeError("R3 endpoint evaluator wrapper SHA256 differs from frozen manifest")
    sys.path.insert(0, str(FROZEN_ADAPTER_DIR))
    sys.path.insert(0, str(FROZEN_OVERLAY))
    import terminal_rlsd

    overlay_package = FROZEN_OVERLAY / "terminal_rlsd"
    if str(overlay_package) in terminal_rlsd.__path__:
        terminal_rlsd.__path__.remove(str(overlay_package))
    terminal_rlsd.__path__.insert(0, str(overlay_package))
    for module_name in ("terminal_rlsd.termigen_skyrl_env", "terminal_rlsd.termigen_env"):
        sys.modules.pop(module_name, None)
        if hasattr(terminal_rlsd, module_name.rsplit(".", 1)[-1]):
            delattr(terminal_rlsd, module_name.rsplit(".", 1)[-1])
    frozen_env = importlib.import_module("terminal_rlsd.termigen_env")
    frozen_sky_env = importlib.import_module("terminal_rlsd.termigen_skyrl_env")
    terminal_rlsd.TermiGenSifEnv = frozen_env.TermiGenSifEnv
    terminal_rlsd.TermiGenSkyRLEnv = frozen_sky_env.TermiGenSkyRLEnv
    terminal_rlsd.extract_terminal_action = frozen_sky_env.extract_terminal_action
    spec = importlib.util.spec_from_file_location("r3_frozen_task03_eval_core", TASK03_CORE)
    if spec is None or spec.loader is None:
        raise RuntimeError("cannot import the exact frozen N20 evaluator core")
    core = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(core)
    return core


def install_shared_serializer_adapter() -> None:
    if "formal_v22_stage0a_action_format" in sys.modules:
        raise RuntimeError("unexpected action-format module loaded before R3 adapter binding")
    module = types.ModuleType("formal_v22_stage0a_action_format")

    class R3ModeAwareTokenizer:
        def __init__(self, tokenizer, mode: str):
            if mode != "current_thinking":
                raise ValueError(f"unexpected frozen core mode selector: {mode}")
            self.tokenizer = tokenizer

        def apply_chat_template(self, messages, *, add_generation_prompt: bool, tokenize: bool):
            if add_generation_prompt is not False or tokenize is not True:
                raise ValueError("R3 serializer requires tokenize=True and add_generation_prompt=False")
            if not isinstance(messages, list) or len(messages) < 2:
                raise ValueError("R3 inference transcript lacks its initial system/user messages")
            instruction = messages[1].get("content")
            return serialize_inference_prefix(self.tokenizer, messages, instruction)

    module.ModeAwareTokenizer = R3ModeAwareTokenizer
    sys.modules[module.__name__] = module


def verify_base_model_inventory(inventory: dict[str, Any]) -> None:
    for item in inventory["files"]:
        relative = Path(item["path"])
        path = BASE_MODEL / relative
        if relative.is_absolute() or ".." in relative.parts or path.is_symlink() or not path.is_file():
            raise RuntimeError(f"frozen Qwen3-8B asset missing or unsafe: {relative}")
        if path.stat().st_size != int(item["bytes"]) or sha_file(path) != item["sha256"]:
            raise RuntimeError(f"frozen Qwen3-8B asset identity mismatch: {relative}")


def model_identity(condition: str, inventory: dict[str, Any], runtime: dict[str, Any]) -> tuple[Path, dict[str, Any], str]:
    if condition == "BASE":
        model = BASE_MODEL
        config_sha = sha_file(model / "config.json")
        by_name = {item["path"]: item for item in inventory.get("files", [])}
        if config_sha != by_name.get("config.json", {}).get("sha256"):
            raise RuntimeError("BASE Qwen3-8B config identity mismatch")
        index_path = model / "model.safetensors.index.json"
        index = json.loads(index_path.read_text(encoding="utf-8"))
        from safetensors import safe_open

        expected_keys = set(index.get("weight_map", {}))
        observed_keys = set()
        shards = []
        for shard_name in sorted(set(index.get("weight_map", {}).values())):
            relative = Path(str(shard_name))
            shard = model / relative
            if relative.is_absolute() or ".." in relative.parts or shard.is_symlink() or not shard.is_file():
                raise RuntimeError(f"unsafe or missing frozen BASE shard: {relative}")
            frozen = by_name.get(relative.as_posix())
            if frozen is None or shard.stat().st_size != int(frozen["bytes"]) or sha_file(shard) != frozen["sha256"]:
                raise RuntimeError(f"BASE shard differs from frozen model inventory: {relative}")
            with safe_open(str(shard), framework="pt", device="cpu") as handle:
                keys = set(handle.keys())
            if observed_keys & keys:
                raise RuntimeError("duplicate tensor keys across BASE safetensors shards")
            observed_keys.update(keys)
            shards.append({"path": str(shard), "bytes": shard.stat().st_size, "sha256": frozen["sha256"], "tensor_count": len(keys)})
        if observed_keys != expected_keys:
            raise RuntimeError("BASE model tensor keys do not match its index")
        return model, {"path": str(model), "config_sha256": config_sha, "weight_index_sha256": sha_file(index_path), "weight_shards": shards}, config_sha
    if condition != "SFT":
        raise ValueError(f"unknown R3 endpoint condition: {condition}")
    baseline_summary_path = BASE_RUN / "summary.json"
    baseline_seal_path = BASE_RUN / "R3_ENDPOINT_SEAL.json"
    if not baseline_summary_path.is_file():
        raise RuntimeError("R3 paired BASE endpoint must complete before SFT endpoint evaluation")
    if not baseline_seal_path.is_file() or baseline_seal_path.is_symlink():
        raise RuntimeError("R3 paired BASE canonical 40-key seal is missing or unsafe")
    baseline_summary = json.loads(baseline_summary_path.read_text(encoding="utf-8"))
    baseline_seal = json.loads(baseline_seal_path.read_text(encoding="utf-8"))
    if (
        baseline_summary.get("status") != "R3_BASE_QWEN3_8B_ZERO_UPDATE_EVAL_COMPLETE"
        or baseline_summary.get("condition") != "R3_BASE_QWEN3_8B_ZERO_UPDATE"
        or baseline_summary.get("scope") != R3_SCOPE
        or baseline_summary.get("completed_trajectories") != 40
        or baseline_summary.get("target_trajectories") != 40
        or baseline_summary.get("evaluation_manifest_sha256") != sha_file(PAIRED_MANIFEST)
        or baseline_summary.get("optimizer_updates") != 0
        or baseline_summary.get("critic_calls") != 0
        or baseline_summary.get("teacher_forwards") != 0
        or baseline_summary.get("runtime_failure_count") != 0
        or not isinstance(baseline_summary.get("success_count"), int)
        or not 0 <= baseline_summary.get("success_count", -1) <= 40
        or not isinstance(baseline_summary.get("model_calls"), int)
        or not 40 <= baseline_summary.get("model_calls", 0) <= 40 * MAX_TURNS
        or baseline_seal.get("status") != "R3_PAIRED_ENDPOINT_40_OF_40_VALIDATED"
        or baseline_seal.get("condition") != "R3_BASE_QWEN3_8B_ZERO_UPDATE"
        or baseline_seal.get("paired_manifest_sha256") != sha_file(PAIRED_MANIFEST)
        or baseline_seal.get("summary_sha256") != sha_file(baseline_summary_path)
        or baseline_seal.get("trajectories_sha256") != sha_file(BASE_RUN / "trajectories.jsonl")
        or baseline_seal.get("assistant_outputs_sha256") != sha_file(BASE_RUN / "assistant_outputs.jsonl")
        or baseline_seal.get("success_count") != baseline_summary.get("success_count")
        or baseline_seal.get("model_calls") != baseline_summary.get("model_calls")
    ):
        raise RuntimeError("R3 paired BASE endpoint completion contract is not satisfied")
    complete_path = SFT_TRAIN_RUN / "RUN_COMPLETE.json"
    export_manifest_path = SFT_TRAIN_RUN / "exports/final_export_manifest.json"
    if not complete_path.is_file() or not export_manifest_path.is_file():
        raise RuntimeError("R3 SFT U15 final export is not sealed")
    complete = json.loads(complete_path.read_text(encoding="utf-8"))
    export_manifest = json.loads(export_manifest_path.read_text(encoding="utf-8"))
    if (
        complete != {**export_manifest, "status": "R3_SFT_15_UPDATES_COMPLETE"}
        or complete.get("status") != "R3_SFT_15_UPDATES_COMPLETE"
        or export_manifest.get("runtime_identity") != runtime
        or export_manifest.get("optimizer_updates") != 15
        or export_manifest.get("training_manifest_sha256") != sha_file(TRAIN_MANIFEST)
        or export_manifest.get("training_jsonl_sha256") != sha_file(JSONL)
        or export_manifest.get("base_model_inventory_sha256") != sha_file(MODEL_INVENTORY)
        or export_manifest.get("base_model_config_sha256") != inventory.get("model_config_sha256")
        or export_manifest.get("training_config") != r3_train_sft_protocol192.TRAINING_CONFIG
        or export_manifest.get("examples") != 19
        or export_manifest.get("action_label_token_presentations") != 48087
        or export_manifest.get("r3_execution_commit") != manifest.get("r3_execution_commit")
    ):
        raise RuntimeError("R3 SFT final export does not certify exactly U15")
    model = Path(export_manifest["export_path"])
    if model != SFT_TRAIN_RUN / "exports/final_sft" or model.is_symlink() or not model.is_dir():
        raise RuntimeError("R3 SFT final export path is not the frozen output")
    file_rows = export_manifest.get("export_files", [])
    if not file_rows:
        raise RuntimeError("R3 SFT final export manifest has no file inventory")
    for item in file_rows:
        relative = Path(item["path"])
        path = model / relative
        if relative.is_absolute() or ".." in relative.parts or path.is_symlink() or not path.is_file():
            raise RuntimeError(f"R3 SFT export has missing or unsafe file: {relative}")
        if path.stat().st_size != int(item["bytes"]) or sha_file(path) != item["sha256"]:
            raise RuntimeError(f"R3 SFT export file hash mismatch: {relative}")
    config_path = model / "config.json"
    index_path = model / "model.safetensors.index.json"
    if not config_path.is_file() or not index_path.is_file():
        raise RuntimeError("R3 SFT export config or safetensors index missing")
    from safetensors import safe_open
    from transformers import AutoConfig, AutoModelForCausalLM

    config = AutoConfig.from_pretrained(str(model), local_files_only=True, trust_remote_code=False)
    if getattr(config, "model_type", None) != "qwen3" or getattr(config, "architectures", None) != ["Qwen3ForCausalLM"]:
        raise RuntimeError("R3 U15 config does not map to the pinned Qwen3ForCausalLM architecture")
    AutoModelForCausalLM._model_mapping[type(config)]
    index = json.loads(index_path.read_text(encoding="utf-8"))
    expected_keys = set(index.get("weight_map", {}))
    observed_keys = set()
    shards = []
    for shard_name in sorted(set(index.get("weight_map", {}).values())):
        relative = Path(str(shard_name))
        shard = model / relative
        if relative.is_absolute() or ".." in relative.parts or shard.is_symlink() or not shard.is_file():
            raise RuntimeError(f"unsafe or missing R3 SFT weight shard: {relative}")
        with safe_open(str(shard), framework="pt", device="cpu") as handle:
            keys = set(handle.keys())
        if observed_keys & keys:
            raise RuntimeError("duplicate tensor keys across R3 SFT safetensors shards")
        observed_keys.update(keys)
        shards.append({"path": str(shard), "bytes": shard.stat().st_size, "sha256": sha_file(shard), "tensor_count": len(keys)})
    if observed_keys != expected_keys:
        raise RuntimeError("R3 SFT shard tensor keys do not match the weight index")
    config_sha = sha_file(config_path)
    return model, {"path": str(model), "config_sha256": config_sha, "weight_index_sha256": sha_file(index_path), "weight_shards": shards}, config_sha


def load_projected_rows(core, manifest: dict[str, Any]) -> tuple[dict[str, dict], dict[str, int], int, int]:
    if sha_file(PARQUET) != EXPECTED_PARQUET_SHA256:
        raise RuntimeError("frozen N20 training Parquet SHA256 mismatch")
    import pyarrow.parquet as pq

    columns = ["prompt", "env_class"] + [f"extra_info.{key}" for key in EXTRA_INFO_ALLOWLIST]
    table = pq.read_table(PARQUET, columns=columns)
    row_by_task: dict[str, dict] = {}
    lengths = {}
    from transformers import AutoTokenizer

    tokenizer = AutoTokenizer.from_pretrained(str(BASE_MODEL), local_files_only=True, trust_remote_code=False, use_fast=True)
    tokenizer.padding_side = "left"
    install_shared_serializer_adapter()
    adapter = sys.modules["formal_v22_stage0a_action_format"].ModeAwareTokenizer(tokenizer, "current_thinking")
    for row in table.to_pylist():
        info = {}
        for key in EXTRA_INFO_ALLOWLIST:
            flattened = row.get(key)
            nested = row.get(f"extra_info.{key}")
            value = flattened if flattened is not None else nested
            info[key] = value
        task_id = str(info.get("task_id", ""))
        if not task_id or task_id in row_by_task:
            raise RuntimeError("projected N20 endpoint task ID missing or duplicated")
        prompt = row.get("prompt")
        if not isinstance(prompt, list) or len(prompt) != 2:
            raise RuntimeError(f"N20 endpoint task prompt is not system+user: {task_id}")
        instruction = info.get("task_instruction")
        if prompt[1].get("content") != instruction:
            raise RuntimeError(f"N20 prompt and task instruction mismatch: {task_id}")
        lengths[task_id] = len(adapter.apply_chat_template(prompt, add_generation_prompt=False, tokenize=True))
        row_by_task[task_id] = {"prompt": prompt, "env_class": row["env_class"], "extra_info": info}
    if len(row_by_task) != 20:
        raise RuntimeError(f"expected 20 projected N20 tasks, got {len(row_by_task)}")
    entries = manifest.get("entries", [])
    if len(entries) != 40:
        raise RuntimeError("R3 paired endpoint manifest must contain 40 keys")
    pairs = [(str(entry["task_id"]), int(entry["eval_slot"])) for entry in entries]
    if len(set(pairs)) != 40 or set(slot for _, slot in pairs) != {0, 1}:
        raise RuntimeError("R3 paired endpoint task/slot identities are not unique")
    from terminal_rlsd.termigen_skyrl_env import ENDLESS_SYSTEM_MESSAGE

    sif_checked = set()
    source_checked = set()
    for entry in entries:
        task_id = str(entry["task_id"])
        row = row_by_task.get(task_id)
        if row is None:
            raise RuntimeError(f"endpoint manifest task is absent from projected Parquet: {task_id}")
        info = row["extra_info"]
        if row["env_class"] != core.EXPECTED_ENV_CLASS or entry.get("env_class") != core.EXPECTED_ENV_CLASS:
            raise RuntimeError("R3 endpoint environment class mismatch")
        if row["prompt"][0] != {"role": "system", "content": ENDLESS_SYSTEM_MESSAGE}:
            raise RuntimeError(f"frozen N20 system prompt mismatch: {task_id}")
        if core.canonical_sha(row["prompt"]) != entry.get("student_prompt_sha256"):
            raise RuntimeError(f"frozen student prompt hash mismatch: {task_id}")
        if hashlib.sha256(str(info["task_instruction"]).encode("utf-8")).hexdigest() != entry.get("task_instruction_sha256"):
            raise RuntimeError(f"frozen task instruction hash mismatch: {task_id}")
        if "oracle_guideline" in json.dumps(row["prompt"], ensure_ascii=False):
            raise RuntimeError("teacher guideline found in R3 endpoint student prompt")
        if set(info) != set(EXTRA_INFO_ALLOWLIST):
            raise RuntimeError("R3 endpoint Parquet projection does not match the exact environment allowlist")
        if "oracle_guideline" in info or "reward_spec" in info:
            raise RuntimeError("privileged/reward field entered the R3 environment allowlist")
        for key in EXTRA_INFO_ALLOWLIST:
            if key not in info:
                raise RuntimeError(f"missing frozen R3 environment field {key}: {task_id}")
        if info["sif_path"] != entry["sif_path"] or info["sif_sha256"] != entry["sif_sha256"]:
            raise RuntimeError(f"frozen N20 SIF binding mismatch: {task_id}")
        if task_id not in sif_checked:
            sif_path = Path(entry["sif_path"])
            if not sif_path.is_file() or sif_path.is_symlink() or sif_path.stat().st_size != int(entry["sif_bytes"]):
                raise RuntimeError(f"frozen N20 SIF is missing or wrong size: {task_id}")
            if sha_file(sif_path) != entry["sif_sha256"]:
                raise RuntimeError(f"frozen N20 SIF hash mismatch: {task_id}")
            sif_checked.add(task_id)
        if task_id not in source_checked:
            source = Path(entry["source_path"])
            if not source.is_dir() or core.tree_sha(source) != entry["source_tree_sha256"]:
                raise RuntimeError(f"frozen N20 source tree hash mismatch: {task_id}")
            source_checked.add(task_id)
        if not Path(info["tests_path"]).is_dir() or not os.access(info["apptainer_path"], os.X_OK):
            raise RuntimeError(f"frozen verifier or Apptainer executable unavailable: {task_id}")
        if int(info["agent_timeout_sec"]) != 300 or int(info["verifier_timeout_sec"]) != int(entry["verifier_timeout_sec"]):
            raise RuntimeError(f"frozen N20 timeout contract mismatch: {task_id}")
        seed = 830000 + int(entry["n20_task_order"]) * 10 + int(entry["eval_slot"])
        if int(entry["eval_seed"]) != seed:
            raise RuntimeError(f"R3 paired endpoint seed mapping mismatch: {task_id}")
    return row_by_task, lengths, len(sif_checked), len(source_checked)


def load_manifest_and_bindings() -> tuple[dict[str, Any], dict[str, Any]]:
    manifest_sha = sha_file(PAIRED_MANIFEST)
    manifest = json.loads(PAIRED_MANIFEST.read_text(encoding="utf-8"))
    if manifest.get("status") != "FROZEN_BEFORE_FIRST_R3_MODEL_CALL" or manifest.get("evaluation", {}).get("scope") != R3_SCOPE:
        raise RuntimeError("R3 paired endpoint manifest status/scope mismatch")
    if manifest.get("r3_execution_commit") != subprocess.run(
        ["git", "rev-parse", "HEAD"], cwd=REPO_ROOT, check=True, capture_output=True, text=True
    ).stdout.strip():
        raise RuntimeError("R3 endpoint manifest execution commit differs from current source checkout")
    bindings = manifest.get("r3_source_bindings", {})
    if manifest.get("evaluation", {}).get("trajectory_count") != 40 or manifest.get("evaluation", {}).get("task_count") != 20:
        raise RuntimeError("R3 endpoint manifest is not a 20-task/40-trajectory grid")
    if bindings.get("generation_mode") != GENERATION_MODE:
        raise RuntimeError("R3 generation mode differs from the text-reconstructed contract")
    if sha_file(TRAIN_MANIFEST) != manifest.get("r3_training_manifest_sha256"):
        raise RuntimeError("R3 training manifest changed after endpoint freeze")
    return manifest, bindings | {"paired_manifest_sha256": manifest_sha}


def build_preflight(condition: str, *, perform_adapter_probe: bool) -> tuple[Any, dict, list, dict, dict, Path]:
    sys.path.insert(0, str(REPO_ROOT / "scripts"))
    try:
        import r3_train_sft_protocol192
    finally:
        sys.path.remove(str(REPO_ROOT / "scripts"))
    runtime = r3_train_sft_protocol192.runtime_identity()
    manifest, bindings = load_manifest_and_bindings()
    validate_generation_contract(manifest.get("evaluation", {}))
    validate_reserved_run_roots(condition)
    if sha_file(PARQUET) != EXPECTED_PARQUET_SHA256:
        raise RuntimeError("frozen N20 Parquet identity mismatch")
    inventory_sha = sha_file(MODEL_INVENTORY)
    train_manifest = json.loads(TRAIN_MANIFEST.read_text(encoding="utf-8"))
    if inventory_sha != train_manifest.get("model_inventory_sha256"):
        raise RuntimeError("frozen Qwen3-8B inventory differs from the R3 training manifest")
    inventory = json.loads(MODEL_INVENTORY.read_text(encoding="utf-8"))
    verify_base_model_inventory(inventory)
    if condition == "BASE":
        model_path, identity, config_sha = model_identity(condition, inventory, runtime)
        run_dir = BASE_RUN
        condition_label = "R3_BASE_QWEN3_8B_ZERO_UPDATE"
    else:
        model_path, identity, config_sha = model_identity(condition, inventory, runtime)
        run_dir = SFT_RUN
        condition_label = "R3_SFT_SEED17_FINAL_U15"
    source_model_id = manifest["model"]
    if source_model_id.get("id") != "Qwen3-8B" or Path(source_model_id.get("path", "")) != BASE_MODEL:
        raise RuntimeError("R3 endpoint base model path/id mismatch")
    core = load_core(bindings)
    core.TASK03_ROOT = R3_ROOT
    core.N20_ROOT = N20_ROOT
    core.ROOT = R3_ROOT
    core.MANIFEST = PAIRED_MANIFEST
    core.TRAIN_PARQUET = PARQUET
    core.BASE_MODEL = BASE_MODEL
    core.MODEL = model_path
    core.EXPECTED_MANIFEST_SHA256 = bindings["paired_manifest_sha256"]
    core.EXPECTED_PARQUET_SHA256 = EXPECTED_PARQUET_SHA256
    core.EXPECTED_MODEL_CONFIG_SHA256 = config_sha
    core.EXPECTED_ENV_CLASS = "termigen_formal_v23_h8_screen"
    core.MAX_INPUT_TOKENS = MAX_INPUT_TOKENS
    core.MAX_GENERATE_TOKENS_PER_TURN = MAX_GENERATE_TOKENS_PER_TURN
    core.MAX_TURNS = MAX_TURNS
    core.MAX_OUTPUT_CHARS = MAX_OUTPUT_CHARS
    core.CONDITION = condition_label
    core.RUN_DIR = run_dir
    preflight_path = STATUS_DIR / f"{condition.lower()}_endpoint_preflight.json"
    core.PREFLIGHT_PATH = preflight_path
    rows, lengths, sif_count, source_count = load_projected_rows(core, manifest)
    entries = manifest["entries"]
    model_identity_record = identity
    audit = live_host_audit(run_dir)
    ensure_safe_output_scaffolding(R3_ROOT, run_dir, STATUS_DIR)
    report = {
        "status": "R3_PAIRED_ENDPOINT_MODEL_FREE_PREFLIGHT_PASS",
        "scope": R3_SCOPE,
        "condition": condition_label,
        "runtime_identity": runtime,
        "paired_manifest_sha256": bindings["paired_manifest_sha256"],
        "training_manifest_sha256": sha_file(TRAIN_MANIFEST),
        "training_parquet_sha256": EXPECTED_PARQUET_SHA256,
        "model_path": str(model_path),
        "model_config_sha256": config_sha,
        "evaluation_model_identity": model_identity_record,
        "evaluator_wrapper_sha256": sha_file(Path(__file__).resolve()),
        "frozen_core_sha256": sha_file(TASK03_CORE),
        "task_count": 20,
        "target_trajectories": 40,
        "qualified_tasks": len(rows),
        "tokenized_prompt_lengths": lengths,
        "prompt_length_summary": {
            "min": min(lengths.values()),
            "median": sorted(lengths.values())[len(lengths) // 2],
            "max": max(lengths.values()),
        },
        "sif_hashes_verified": sif_count,
        "source_tree_hashes_verified": source_count,
        "student_parquet_columns": ["prompt", "env_class", *[f"extra_info.{key}" for key in EXTRA_INFO_ALLOWLIST]],
        "student_environment_allowlist": list(EXTRA_INFO_ALLOWLIST),
        "teacher_guideline_passed_to_student": False,
        "reward_spec_passed_to_student": False,
        "generation_mode": GENERATION_MODE,
        "generation_settings": manifest["evaluation"]["generation_sampling"],
        "fresh_host_audit": audit,
        "model_loads": 0,
        "model_forward_calls": 0,
        "generation_requests": 0,
        "optimizer_updates": 0,
        "critic_calls": 0,
        "teacher_forwards": 0,
        "endpoint_trajectories": 0,
    }
    if condition == "BASE" and perform_adapter_probe:
        report["adapter_probe"] = core.run_model_free_adapter_probe(rows)
        report["adapter_probe"]["target_model_call"] = False
    return core, manifest, entries, rows, report, preflight_path


def run_condition(condition: str) -> None:
    core, manifest, entries, rows, current, report_path = build_preflight(condition, perform_adapter_probe=False)
    if condition == "BASE":
        run_dir = BASE_RUN
    else:
        run_dir = SFT_RUN
    if not report_path.is_file():
        raise RuntimeError(f"R3 endpoint preflight record missing: {report_path}")
    # make_preflight wrote a first durable record using exclusive creation. Re-read it
    # before the single evaluator launch path and compare every immutable identity.
    recorded = json.loads(report_path.read_text(encoding="utf-8"))
    current_bytes = dict(current)
    current_bytes.pop("fresh_host_audit", None)
    recorded_bytes = dict(recorded)
    recorded_bytes.pop("fresh_host_audit", None)
    recorded_bytes.pop("adapter_probe", None)
    if recorded_bytes != current_bytes:
        raise RuntimeError("R3 endpoint preflight record does not match the current frozen inputs")
    audit = live_host_audit(run_dir)
    # Fresh resource check immediately before the model-serving engine is constructed.
    if audit["disk_free_bytes"] < DISK_GUARD_BYTES or not audit["gpu_idle"]:
        raise RuntimeError("R3 endpoint immediate prelaunch resource gate failed")
    original_write = core.write_new_json

    def r3_write(path: Path, payload: dict[str, Any]) -> None:
        if payload.get("scope") == "IN_POOL_PRELIMINARY_TASK03_ENDPOINT":
            payload["scope"] = R3_SCOPE
            payload["r3_paired_manifest_sha256"] = core.EXPECTED_MANIFEST_SHA256
        if path.name == "RUN_STARTED.json":
            payload["immediate_prelaunch_attestation_sha256"] = sha_file(attestation_path)
        original_write(path, payload)

    original_append = core._append_fsync

    def r3_append(path: Path, payload: dict[str, Any], *, create: bool = False) -> None:
        if payload.get("event") == "run_complete" and payload.get("scope") == "IN_POOL_PRELIMINARY_TASK03_ENDPOINT":
            payload["scope"] = R3_SCOPE
            payload["r3_paired_manifest_sha256"] = core.EXPECTED_MANIFEST_SHA256
        original_append(path, payload, create=create)

    core.write_new_json = r3_write
    core._append_fsync = r3_append
    attestation_path = STATUS_DIR / f"{condition.lower()}_immediate_prelaunch_attestation.json"
    if attestation_path.exists():
        raise FileExistsError(f"R3 immediate prelaunch attestation already exists: {attestation_path}")
    write_new(
        attestation_path,
        {
            "status": "R3_ENDPOINT_IMMEDIATE_PRELAUNCH_PASS",
            "condition": condition,
            "condition_label": core.CONDITION,
            "paired_manifest_sha256": core.EXPECTED_MANIFEST_SHA256,
            "model_path": str(core.MODEL),
            "model_config_sha256": core.EXPECTED_MODEL_CONFIG_SHA256,
            "runtime_identity": current["runtime_identity"],
            "run_root": str(run_dir),
            "evaluator_wrapper_sha256": sha_file(Path(__file__).resolve()),
            "frozen_core_sha256": sha_file(TASK03_CORE),
            "generation_mode": GENERATION_MODE,
            "generation_settings": manifest["evaluation"]["generation_sampling"],
            "target_trajectories": 40,
            "preflight_sha256": sha_file(report_path),
            "fresh_host_audit": audit,
            "model_loads": 0,
            "model_forward_calls": 0,
            "generation_requests": 0,
            "optimizer_updates": 0,
            "critic_calls": 0,
            "teacher_forwards": 0,
            "endpoint_trajectories": 0,
        },
    )
    core.run_base(manifest, entries, rows, recorded)
    seal = validate_completed_endpoint(
        core.CONDITION,
        core.EXPECTED_MANIFEST_SHA256,
        core.EXPECTED_MODEL_CONFIG_SHA256,
        current["runtime_identity"],
        run_dir,
    )
    write_new(run_dir / "R3_ENDPOINT_SEAL.json", seal)


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--condition", choices=("BASE", "SFT"), required=True)
    parser.add_argument("--preflight-only", action="store_true")
    parser.add_argument("--run-eval", action="store_true")
    args = parser.parse_args()
    if args.preflight_only == args.run_eval:
        parser.error("choose exactly one of --preflight-only or --run-eval")
    if args.preflight_only:
        core, manifest, entries, rows, report, preflight_path = build_preflight(
            args.condition, perform_adapter_probe=(args.condition == "BASE")
        )
        if preflight_path.exists():
            raise FileExistsError(f"R3 endpoint preflight already exists; refusing overwrite: {preflight_path}")
        write_new(preflight_path, report)
        return
    run_condition(args.condition)


if __name__ == "__main__":
    main()
