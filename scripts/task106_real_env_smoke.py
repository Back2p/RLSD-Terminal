#!/usr/bin/env python3
"""One-shot, model-free Task106 real TermiGen environment smoke.

The only permitted launch is two isolated controls on the first frozen TRAIN10
task with an independently authenticated successful Task83 reference trace:
pristine-negative (no task command) and reference-positive (recorded response
sequence).  The script never loads a model, tokenizer, CUDA, Ray, or API client.
"""

from __future__ import annotations

import argparse
import asyncio
import copy
from contextlib import contextmanager
from datetime import datetime, timezone
import hashlib
import importlib.util
import json
import os
from pathlib import Path
import shutil
import stat
import subprocess
import sys
import types
import uuid
from typing import Any, Mapping


REPO_ROOT = Path(__file__).resolve().parents[1]
SOURCE_ROOT = REPO_ROOT / "src"
if str(SOURCE_ROOT) not in sys.path:
    sys.path.insert(0, str(SOURCE_ROOT))


TASK_ID = "task_000000_1ae11682"
TASK106_RUN_ID = "task106-train-only-real-environment-smoke-20261020"
EXPECTED_TASK86_MANIFEST_SHA256 = "b529ca5322cff1e7c7dfebf78075ab2a04cb4cc6e5efb953e5a7ec736d8a9b7e"
TASK86_MANIFEST = Path("/mnt/data/ywj/task86_sft_grpo_20261018/manifests/task86_split_eval_manifest.json")
TASK86_SCHEDULE = Path("/mnt/data/ywj/task86_sft_grpo_20261018/data/grpo_train10_schedule_seed17_recovery03.parquet")
EXPECTED_SCHEDULE_SHA256 = "5db4eeef935468be20da4499f44a16c2ae267d7805072c2269d55e4838bb7f5c"
TASK83_PROVENANCE = Path("/mnt/data/ywj/task83_sft_grpo_n20_seed17_20261017_run_v2/metrics/provenance.jsonl")
EXPECTED_TASK83_PROVENANCE_SHA256 = "2c8b1f89edaec6b4a8437261bd6f1dd8ef14c1586e617c05fd172d22b40e6b30"
REFERENCE_ROLLOUT_ID = "d28d81d96c75444db9af87095a1865e1"
REFERENCE_SAMPLE_DIR = Path(
    "/mnt/data/ywj/task83_sft_grpo_n20_seed17_20261017_run_v2/metrics/runtime/"
    "update_01/task_000000_1ae11682/sample_04"
)
EXPECTED_REFERENCE_OUTPUTS_SHA256 = "aac94a0d871bc6e968321a81fddc255410032837ab3d9c8204a423e31d7d617f"
EXPECTED_REFERENCE_JOURNAL_SHA256 = "65774630d05f26b0a3490226df25bb429de5cd4038ccd844f69807397d5d3d13"
EXPECTED_REFERENCE_COMMAND_SHA256 = "fabe6531b35b9ef9671530e3fce86dcf1526be972a320799d295ef583da218b0"
EXPECTED_TASK_TREE_SHA256 = "99f84e1450bca0660b8a3b2e01a5fd0e22f1b1681bd01d8a486f4e51451ec474"
EXPECTED_TESTS_TREE_SHA256 = "0dde61d9e798453881eb4c0ce7e00bd0e94aefdc758cae7b62898f0d969c21e0"
EXPECTED_INSTRUCTION_SHA256 = "ca4e36aa764976848f8a761473b7164df748ad715c37ba4894b237b44ed2f8a7"
EXPECTED_SIF_SHA256 = "083d7d4285ecfaa7f17d6ff021a4c7bd184dffbf064ebe6f14fc4cee008bc2ee"
EXPECTED_SOURCE_COMMIT = "99f4c74b75faacf21e53d3dc01df170902e924cb"
EXPECTED_SIF_BYTES = 110850048
EXPECTED_APPTAINER_VERSION = "apptainer version 1.5.3-3.el8"
EXPECTED_SKYRL_COMMIT = "fc591709e31e215c0147db748cb03208bb1c9e8b"
EXPECTED_SKYRL_SHA256 = "1f092e87bdc5b91c3ed644deb4bcb5a76c50f018449d5bd2db60f526bae12e0b"
TASK83_RUN_ROOT = Path("/mnt/data/ywj/task83_sft_grpo_n20_seed17_20261017_run_v2")
TASK86_ROOT = Path("/mnt/data/ywj/task86_sft_grpo_20261018")
EXPECTED_PYTHON = Path("/mnt/data/ywj/rlsd_terminal_runtime08/venv/bin/python")
RUN_ROOT = Path("/mnt/data/ywj/task106_real_train_env_smoke_20261020")
QUALIFICATION_ROOT = Path("/mnt/data/ywj/task106_real_train_env_smoke_20261020_qualification")
MIN_FREE_BYTES = 5 * 1024**3
MIN_AVAILABLE_MEMORY_BYTES = 2 * 1024**3

SKYRL_RELATIVE = Path("skyrl-train/skyrl_train/generators/skyrl_gym_generator.py")
PINNED_SKYRL_SOURCE = Path(
    "/mnt/data/ywj/rlsd_terminal_runtime08/tmp/skyrl-upstream" / SKYRL_RELATIVE
)
APPTAINER_DEFAULT = Path(
    "/mnt/data/ywj/rlsd_terminal_fakeroot_helper_retry/apptainer-1.5.3/bin/apptainer"
)
FROZEN_UV_CACHE = Path(
    "/mnt/data/ywj/formal_v23_forward_only_phase_a_20260922/"
    "bundle_nested_e687fa4/relay/uv_cache_seed"
)
FROZEN_RELAY_LOGS = Path(
    "/mnt/data/ywj/formal_v23_monday_n36_pilot_20260926/recovery/"
    "post_incident_n20_20260927/training/seed17_n20_controlled_20260927/runtime/relay_logs"
)


class GateError(RuntimeError):
    pass


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def tree_sha256(root: Path) -> str:
    digest = hashlib.sha256()
    for path in sorted(item for item in root.rglob("*") if item.is_file()):
        relative = path.relative_to(root).as_posix().encode("utf-8")
        digest.update(len(relative).to_bytes(8, "big"))
        digest.update(relative)
        digest.update(path.stat().st_size.to_bytes(8, "big"))
        with path.open("rb") as handle:
            for chunk in iter(lambda: handle.read(1024 * 1024), b""):
                digest.update(chunk)
    return digest.hexdigest()


def bind_tree_sha256(root: Path) -> str:
    """Hash bind inputs without following cache symlinks outside the tree."""
    digest = hashlib.sha256()
    paths = sorted(root.rglob("*")) if root.is_dir() else [root]
    for path in paths:
        relative = path.relative_to(root).as_posix().encode("utf-8") if path != root else b"."
        metadata = path.lstat()
        digest.update(len(relative).to_bytes(8, "big"))
        digest.update(relative)
        if stat.S_ISLNK(metadata.st_mode):
            target = os.readlink(path).encode("utf-8")
            digest.update(b"L")
            digest.update(len(target).to_bytes(8, "big"))
            digest.update(target)
        elif stat.S_ISREG(metadata.st_mode):
            digest.update(b"F")
            digest.update(metadata.st_size.to_bytes(8, "big"))
            with path.open("rb") as handle:
                for chunk in iter(lambda: handle.read(1024 * 1024), b""):
                    digest.update(chunk)
        elif stat.S_ISDIR(metadata.st_mode):
            digest.update(b"D")
        else:
            raise GateError(f"unsupported file type in runtime bind: {path.name}")
    return digest.hexdigest()


def canonical_json(value: Any) -> bytes:
    return json.dumps(value, ensure_ascii=False, allow_nan=False, sort_keys=True,
                      separators=(",", ":")).encode("utf-8")


def sha256_json(value: Any) -> str:
    return hashlib.sha256(canonical_json(value)).hexdigest()


def _jsonable(value: Any) -> Any:
    if hasattr(value, "tolist"):
        return _jsonable(value.tolist())
    if hasattr(value, "item") and callable(value.item):
        return _jsonable(value.item())
    if isinstance(value, Mapping):
        return {str(key): _jsonable(item) for key, item in value.items()}
    if isinstance(value, (list, tuple)):
        return [_jsonable(item) for item in value]
    if value is None or isinstance(value, (str, int, float, bool)):
        return value
    raise GateError(f"unsupported frozen input value type: {type(value).__name__}")


def _require_sha(path: Path, expected: str, label: str) -> str:
    if not path.is_file():
        raise GateError(f"missing {label}: {path}")
    observed = sha256_file(path)
    if observed != expected:
        raise GateError(f"{label} SHA256 mismatch")
    return observed


def _first_authenticated_reference(provenance_path: Path, train_ids: list[str]) -> dict[str, Any]:
    success_by_task: dict[str, list[dict[str, Any]]] = {task_id: [] for task_id in train_ids}
    with provenance_path.open("r", encoding="utf-8") as handle:
        for line in handle:
            row = json.loads(line)
            for trajectory in row.get("trajectories", []):
                task_id = trajectory.get("task_id")
                if task_id in success_by_task and trajectory.get("terminal_reward") == 1.0:
                    success_by_task[task_id].append({
                        "global_step": row.get("global_step"),
                        "rollout_id": trajectory.get("rollout_id"),
                        "termination_reason": trajectory.get("termination_reason"),
                        "metadata": trajectory.get("metadata", {}),
                    })
    for task_id in train_ids:
        candidates = success_by_task[task_id]
        if candidates:
            candidate = candidates[0]
            if task_id != TASK_ID or candidate.get("rollout_id") != REFERENCE_ROLLOUT_ID:
                raise GateError("deterministic first-success TRAIN task differs from frozen selection")
            if candidate.get("termination_reason") != "stop":
                raise GateError("reference trace is not a normally stopped successful rollout")
            metadata = candidate.get("metadata") or {}
            if metadata.get("sample_index") != 3 or candidate.get("global_step") != 1:
                raise GateError("reference trace provenance does not bind to frozen sample_04")
            return candidate
    raise GateError("no authenticated successful reference exists in frozen TRAIN10")


def _load_task_row() -> dict[str, Any]:
    try:
        import pandas as pd
    except Exception as exc:  # pragma: no cover - server dependency gate
        raise GateError("fixed Python environment cannot import pandas/parquet reader") from exc
    frame = pd.read_parquet(TASK86_SCHEDULE)
    if not {"prompt", "env_class", "extra_info"}.issubset(frame.columns):
        raise GateError("frozen Task86 schedule schema mismatch")
    matching = []
    for raw in frame.to_dict(orient="records"):
        extra = _jsonable(raw.get("extra_info") or {})
        if isinstance(extra, dict) and extra.get("task_id") == TASK_ID:
            matching.append({"prompt": _jsonable(raw["prompt"]),
                             "env_class": _jsonable(raw["env_class"]),
                             "extra_info": extra})
    if len(matching) != 2:
        raise GateError("frozen TRAIN task must have exactly two schedule rows")
    first = matching[0]
    stable_keys = (
        "task_id", "task_instruction", "sif_path", "sif_sha256", "tests_path",
        "source_path", "task_tree_sha256", "source_commit", "apptainer_path",
        "agent_timeout_sec", "verifier_timeout_sec", "instance_binds",
        "instance_environment",
    )
    first_input = {"prompt": first["prompt"], "env_class": first["env_class"],
                   "extra_info": {key: first["extra_info"].get(key) for key in stable_keys}}
    for other in matching[1:]:
        other_input = {"prompt": other["prompt"], "env_class": other["env_class"],
                       "extra_info": {key: other["extra_info"].get(key) for key in stable_keys}}
        if sha256_json(other_input) != sha256_json(first_input):
            raise GateError("duplicated schedule rows disagree on task/environment inputs")
    return first


def _parse_manifest() -> tuple[dict[str, Any], list[str]]:
    _require_sha(TASK86_MANIFEST, EXPECTED_TASK86_MANIFEST_SHA256, "Task86 split manifest")
    manifest = json.loads(TASK86_MANIFEST.read_text(encoding="utf-8"))
    train = manifest.get("train_task_ids")
    heldout = manifest.get("heldout_eval_task_ids")
    if not isinstance(train, list) or not isinstance(heldout, list):
        raise GateError("Task86 split manifest lacks task lists")
    if len(train) != 10 or len(set(train)) != 10 or len(heldout) != 10 or len(set(heldout)) != 10:
        raise GateError("Task86 TRAIN10/heldout task identity is malformed")
    if set(train) & set(heldout) or TASK_ID not in train or TASK_ID in heldout:
        raise GateError("selected task is missing from TRAIN10 or overlaps heldout evaluation")
    _require_sha(TASK86_SCHEDULE, EXPECTED_SCHEDULE_SHA256, "Task86 frozen schedule")
    _require_sha(TASK83_PROVENANCE, EXPECTED_TASK83_PROVENANCE_SHA256, "Task83 provenance")
    return manifest, train


def _load_certified_reference() -> tuple[list[str], dict[str, Any]]:
    outputs_path = REFERENCE_SAMPLE_DIR / "raw_assistant_outputs.jsonl"
    journal_path = REFERENCE_SAMPLE_DIR / "terminal_env_journal.jsonl"
    _require_sha(outputs_path, EXPECTED_REFERENCE_OUTPUTS_SHA256, "certified reference outputs")
    _require_sha(journal_path, EXPECTED_REFERENCE_JOURNAL_SHA256, "certified reference journal")
    outputs = [json.loads(line) for line in outputs_path.read_text(encoding="utf-8").splitlines()]
    journal = [json.loads(line) for line in journal_path.read_text(encoding="utf-8").splitlines()]
    if len(outputs) != 2 or len(journal) != 1:
        raise GateError("certified reference trace turn count changed")
    if [item.get("turn_index") for item in outputs] != [0, 1]:
        raise GateError("certified reference turn order changed")
    if any(item.get("trajectory_id") != REFERENCE_ROLLOUT_ID for item in outputs):
        raise GateError("reference response IDs do not match certified rollout")
    for item in outputs:
        raw = item.get("raw_assistant_text")
        if not isinstance(raw, str) or hashlib.sha256(raw.encode("utf-8")).hexdigest() != item.get("raw_assistant_sha256"):
            raise GateError("certified reference response content hash mismatch")
    from terminal_rlsd.termigen_skyrl_env import extract_terminal_action
    first_action = extract_terminal_action(outputs[0]["raw_assistant_text"])
    second_action = extract_terminal_action(outputs[1]["raw_assistant_text"])
    command = first_action.get("command")
    if first_action.get("type") != "command" or second_action.get("type") != "done":
        raise GateError("certified response sequence is not one command followed by done")
    command_sha = hashlib.sha256(str(command).encode("utf-8")).hexdigest()
    if command_sha != EXPECTED_REFERENCE_COMMAND_SHA256:
        raise GateError("certified reference action differs from frozen command identity")
    record = journal[0]
    if record.get("task_id") != TASK_ID or record.get("turn_index") != 0 or record.get("action_type") != "command":
        raise GateError("certified environment journal does not bind to selected task/action")
    if hashlib.sha256(str(record.get("command", "")).encode("utf-8")).hexdigest() != command_sha:
        raise GateError("certified response and environment journal command differ")
    if record.get("tests_exposed_to_student") is not False:
        raise GateError("certified reference trace exposed verifier tests")
    return [outputs[0]["raw_assistant_text"], outputs[1]["raw_assistant_text"]], {
        "rollout_id": REFERENCE_ROLLOUT_ID,
        "global_step": 1,
        "sample_index": 3,
        "command_sha256": command_sha,
        "response_sha256": [item["raw_assistant_sha256"] for item in outputs],
    }


def preflight() -> dict[str, Any]:
    if Path(sys.executable).resolve() != EXPECTED_PYTHON.resolve():
        raise GateError("Task106 must use the frozen Task86 Python 3.12.14 environment")
    if sys.version_info[:3] != (3, 12, 14):
        raise GateError("fixed Python version is not 3.12.14")
    manifest, train_ids = _parse_manifest()
    _require_sha(TASK86_SCHEDULE, EXPECTED_SCHEDULE_SHA256, "Task86 frozen schedule")
    row = _load_task_row()
    info = row["extra_info"]
    if row["env_class"] != "termigen_formal_v23_h8_screen":
        raise GateError("selected TRAIN task env_class differs from frozen Task86")
    if info.get("source_commit") != EXPECTED_SOURCE_COMMIT:
        raise GateError("selected task source commit differs from frozen Task86")
    if info.get("sif_sha256") != EXPECTED_SIF_SHA256:
        raise GateError("selected task SIF hash differs from frozen Task86")
    if sha256_file(Path(info["sif_path"])) != EXPECTED_SIF_SHA256:
        raise GateError("selected SIF file hash mismatch")
    if Path(info["sif_path"]).stat().st_size != EXPECTED_SIF_BYTES:
        raise GateError("selected SIF byte size mismatch")
    task_root = Path(info["source_path"])
    tests_root = Path(info["tests_path"])
    task_tree = tree_sha256(task_root)
    tests_tree = tree_sha256(tests_root)
    instruction_path = task_root / "instruction.md"
    instruction_hash = sha256_file(instruction_path)
    if task_tree != EXPECTED_TASK_TREE_SHA256 or info.get("task_tree_sha256") != task_tree:
        raise GateError("selected task source tree identity mismatch")
    if tests_tree != EXPECTED_TESTS_TREE_SHA256:
        raise GateError("selected verifier/test tree identity mismatch")
    if instruction_hash != EXPECTED_INSTRUCTION_SHA256:
        raise GateError("task instruction hash mismatch")
    if hashlib.sha256(info["task_instruction"].encode("utf-8")).hexdigest() != EXPECTED_INSTRUCTION_SHA256:
        raise GateError("training row instruction differs from frozen source instruction")
    prompt = row["prompt"]
    if not isinstance(prompt, list) or len(prompt) != 2 or prompt[-1].get("role") != "user":
        raise GateError("frozen model input is not the expected system/user conversation")
    if prompt[-1].get("content") != info["task_instruction"]:
        raise GateError("frozen prompt task text differs from selected task instruction")
    reference = _first_authenticated_reference(TASK83_PROVENANCE, train_ids)
    _, reference_identity = _load_certified_reference()
    if (reference_identity.get("rollout_id") != REFERENCE_ROLLOUT_ID
            or reference_identity.get("global_step") != 1
            or reference_identity.get("sample_index") != 3
            or reference_identity.get("command_sha256") != EXPECTED_REFERENCE_COMMAND_SHA256
            or len(reference_identity.get("response_sha256", [])) != 2):
        raise GateError("reference trace metadata mismatch")
    if reference.get("rollout_id") != REFERENCE_ROLLOUT_ID:
        raise GateError("Task83 provenance row does not bind to the selected reference")
    apptainer = Path(info["apptainer_path"])
    if apptainer != APPTAINER_DEFAULT or not apptainer.is_file() or not os.access(apptainer, os.X_OK):
        raise GateError("frozen Apptainer executable missing or identity mismatch")
    version = subprocess.run([str(apptainer), "--version"], capture_output=True, text=True, check=False)
    observed_version = (version.stdout or version.stderr).strip()
    if version.returncode != 0 or observed_version != EXPECTED_APPTAINER_VERSION:
        raise GateError("Apptainer version differs from frozen runtime")
    buildcfg = subprocess.run([str(apptainer), "buildcfg"], capture_output=True, text=True, check=False)
    if buildcfg.returncode != 0 or "APPTAINER_SUID_INSTALL=0" not in buildcfg.stdout:
        raise GateError("Apptainer is not the expected non-SUID installation")
    if not Path("/dev/fuse").exists():
        raise GateError("/dev/fuse is unavailable")
    if not Path("/etc/subuid").is_file() or not Path("/etc/subgid").is_file():
        raise GateError("rootless fakeroot mapping files are unavailable")
    if not Path("/mnt/data/ywj").is_dir() or not os.access("/mnt/data/ywj", os.W_OK | os.X_OK):
        raise GateError("controlled output parent is not writable")
    if RUN_ROOT.exists():
        raise GateError("Task106 output root already exists; refusing reuse or retry")
    disk = shutil.disk_usage("/mnt/data/ywj")
    if disk.free < MIN_FREE_BYTES:
        raise GateError("available disk space is below the Task106 5 GiB protection floor")
    mem_available = _mem_available_bytes()
    if mem_available < MIN_AVAILABLE_MEMORY_BYTES:
        raise GateError("available host memory is below the Task106 2 GiB floor")
    for path in (FROZEN_UV_CACHE, FROZEN_RELAY_LOGS,
                 Path(info["apptainer_path"]).parent):
        if not path.exists():
            raise GateError(f"frozen runtime dependency path is missing: {path.name}")
    if _tree_size(FROZEN_UV_CACHE) > 100 * 1024**2:
        raise GateError("private runtime cache copy exceeds the 100 MiB budget")
    writable_binds = []
    bind_identities = []
    for bind in info.get("instance_binds", []):
        src, target, mode = _split_bind(str(bind))
        source_path = Path(src)
        if not source_path.exists():
            raise GateError(f"frozen bind source is missing: {source_path.name}")
        bind_identities.append({
            "source_basename": source_path.name,
            "target": target,
            "mode": mode,
            "tree_sha256": bind_tree_sha256(source_path) if source_path.is_dir() else sha256_file(source_path),
            "bytes": _tree_size(source_path) if source_path.is_dir() else source_path.stat().st_size,
        })
        if mode == "rw":
            if source_path not in {FROZEN_UV_CACHE, FROZEN_RELAY_LOGS}:
                raise GateError("unknown writable bind in frozen Task86 environment")
            writable_binds.append({"source": src, "target": target, "mode": mode})
    if {item["source"] for item in writable_binds} != {str(FROZEN_UV_CACHE), str(FROZEN_RELAY_LOGS)}:
        raise GateError("frozen writable binds do not match the isolated-cache contract")
    if info.get("instance_environment", {}).get("UV_OFFLINE") != "1":
        raise GateError("frozen environment does not enforce offline dependency resolution")
    stable_keys = (
        "task_id", "task_instruction", "sif_path", "sif_sha256", "tests_path",
        "source_path", "task_tree_sha256", "source_commit", "apptainer_path",
        "agent_timeout_sec", "verifier_timeout_sec", "instance_binds",
        "instance_environment",
    )
    effective_input_sha = sha256_json({
        "prompt": prompt,
        "env_class": row["env_class"],
        "extra_info": {key: info.get(key) for key in stable_keys},
    })
    return {
        "status": "PASS",
        "task_id": TASK_ID,
        "train_order": train_ids.index(TASK_ID) + 1,
        "train_task_count": len(train_ids),
        "heldout_overlap": False,
        "split_manifest_sha256": EXPECTED_TASK86_MANIFEST_SHA256,
        "schedule_sha256": EXPECTED_SCHEDULE_SHA256,
        "task_source_commit": EXPECTED_SOURCE_COMMIT,
        "task_tree_sha256": task_tree,
        "instruction_sha256": instruction_hash,
        "verifier_tree_sha256": tests_tree,
        "sif_sha256": EXPECTED_SIF_SHA256,
        "sif_bytes": EXPECTED_SIF_BYTES,
        "python": str(Path(sys.executable).resolve()),
        "python_version": sys.version.split()[0],
        "apptainer": str(apptainer),
        "apptainer_version": observed_version,
        "apptainer_non_suid": True,
        "reference_rollout_id": REFERENCE_ROLLOUT_ID,
        "reference_sample_index": 3,
        "reference_command_sha256": EXPECTED_REFERENCE_COMMAND_SHA256,
        "reference_provenance_sha256": EXPECTED_TASK83_PROVENANCE_SHA256,
        "reference_output_log_sha256": EXPECTED_REFERENCE_OUTPUTS_SHA256,
        "reference_journal_sha256": EXPECTED_REFERENCE_JOURNAL_SHA256,
        "input_sha256": effective_input_sha,
        "writable_binds_to_isolate": writable_binds,
        "runtime_bind_identities": bind_identities,
        "disk_available_bytes": disk.free,
        "disk_floor_bytes": MIN_FREE_BYTES,
        "memory_available_bytes": mem_available,
        "memory_floor_bytes": MIN_AVAILABLE_MEMORY_BYTES,
        "run_root_absent": True,
        "controls": ["pristine_negative", "certified_reference_positive"],
        "model_api_gpu_training_evaluation": "NOT_USED",
    }


def _validate_live_inputs(gate: Mapping[str, Any]) -> None:
    manifest, train_ids = _parse_manifest()
    row = _load_task_row()
    info = row["extra_info"]
    if _require_sha(Path(info["sif_path"]), EXPECTED_SIF_SHA256, "selected SIF") != gate["sif_sha256"]:
        raise GateError("selected SIF changed after preflight")
    if tree_sha256(Path(info["source_path"])) != gate["task_tree_sha256"]:
        raise GateError("selected task source changed after preflight")
    if tree_sha256(Path(info["tests_path"])) != gate["verifier_tree_sha256"]:
        raise GateError("selected verifier/test tree changed after preflight")
    if sha256_file(TASK86_SCHEDULE) != gate["schedule_sha256"]:
        raise GateError("frozen schedule changed after preflight")
    if sha256_file(TASK83_PROVENANCE) != gate["reference_provenance_sha256"]:
        raise GateError("frozen reference provenance changed after preflight")
    responses, reference = _load_certified_reference()
    del responses
    if reference["rollout_id"] != REFERENCE_ROLLOUT_ID or TASK_ID not in train_ids:
        raise GateError("reference identity no longer matches frozen TRAIN10")
    bind_hashes = {}
    for raw in info.get("instance_binds", []):
        src, target, mode = _split_bind(str(raw))
        path = Path(src)
        bind_hashes[(path.name, target, mode)] = (
            bind_tree_sha256(path) if path.is_dir() else sha256_file(path)
        )
    expected_hashes = {
        (item["source_basename"], item["target"], item["mode"]): item["tree_sha256"]
        for item in gate["runtime_bind_identities"]
    }
    if bind_hashes != expected_hashes:
        raise GateError("one or more frozen dependency bind inputs changed after preflight")


def _mem_available_bytes() -> int:
    fields = {}
    with open("/proc/meminfo", "r", encoding="ascii") as handle:
        for line in handle:
            if line.startswith(("MemAvailable:", "MemFree:")):
                name, raw = line.split(":", 1)
                fields[name] = int(raw.strip().split()[0]) * 1024
    return fields.get("MemAvailable", fields.get("MemFree", 0))


def _tree_size(root: Path) -> int:
    total = 0
    for path in root.rglob("*"):
        try:
            metadata = path.lstat()
            if stat.S_ISREG(metadata.st_mode):
                total += metadata.st_size
            elif stat.S_ISLNK(metadata.st_mode):
                total += len(os.readlink(path).encode("utf-8"))
        except OSError as exc:
            raise GateError(f"cannot inspect private-cache source size: {path.name}") from exc
    return total


def _split_bind(value: str) -> tuple[str, str, str]:
    parts = value.rsplit(":", 2)
    if len(parts) != 3 or parts[2] not in {"ro", "rw"}:
        raise GateError("frozen Apptainer bind format is not source:target:mode")
    return parts[0], parts[1], parts[2]


def _write_exclusive(path: Path, value: Mapping[str, Any]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
    data = json.dumps(value, ensure_ascii=False, sort_keys=True, indent=2) + "\n"
    fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as handle:
            handle.write(data)
            handle.flush()
            os.fsync(handle.fileno())
        _fsync_dir(path.parent)
    except Exception:
        raise


def _control_paths(run_root: Path, control: str) -> dict[str, Path]:
    """Return deterministic, control-owned output paths; never share assembly state."""
    if control not in {"pristine_negative", "certified_reference_positive"}:
        raise GateError("unknown Task106 control identity")
    control_root = run_root / "controls" / control
    return {
        "controls_root": run_root / "controls",
        "control_root": control_root,
        "runtime_root": control_root / "termigen_runtime",
        "receipts": control_root / "receipts",
        "private_cache": control_root / "private_uv_cache",
        "private_logs": control_root / "private_relay_logs",
        "runtime_assembly": control_root / "runtime_assembly",
        "apptainer_cache": control_root / "apptainer_cache",
        "apptainer_tmp": control_root / "apptainer_tmp",
        "apptainer_config": control_root / "apptainer_config",
    }


def _require_fresh_control_paths(paths: Mapping[str, Path]) -> None:
    """Fail before side effects if a control-owned path already exists."""
    run_root = paths["controls_root"].parent
    if not run_root.is_absolute() or run_root.is_symlink() or not run_root.is_dir():
        raise GateError("Task106 run root must be an existing private absolute directory")
    controls_root = paths["controls_root"]
    if os.path.lexists(controls_root) and (
        controls_root.is_symlink() or not controls_root.is_dir()
    ):
        raise GateError("Task106 controls root is not a private directory")
    for name in ("control_root", "runtime_root", "receipts", "private_cache",
                 "private_logs", "runtime_assembly", "apptainer_cache",
                 "apptainer_tmp", "apptainer_config"):
        path = paths[name]
        if os.path.lexists(path):
            raise GateError(f"Task106 control output path already exists: {name}")


def _create_control_root(paths: Mapping[str, Path]) -> None:
    """Create the shared parent if needed, then reserve this control root exclusively."""
    controls_root = paths["controls_root"]
    if not os.path.lexists(controls_root):
        try:
            controls_root.mkdir(mode=0o700, parents=False, exist_ok=False)
        except FileExistsError:
            # Another control may have created the parent concurrently; accept only
            # that parent directory, never the control-owned child.
            if controls_root.is_symlink() or not controls_root.is_dir():
                raise GateError("Task106 controls root was concurrently occupied")
    if controls_root.is_symlink() or not controls_root.is_dir():
        raise GateError("Task106 controls root is not a private directory")
    try:
        paths["control_root"].mkdir(mode=0o700, parents=False, exist_ok=False)
    except FileExistsError as exc:
        raise GateError("Task106 control root was concurrently occupied") from exc


def _set_phase(callback, value: str) -> None:
    if callback is not None:
        callback(value)


def _task106_failure_record(run_root: Path, exc: Exception, phase: str) -> dict[str, Any]:
    return {
        "status": "BLOCKED_OR_FAILED_ONE_SHOT_TERMINAL",
        "failed_at_utc": datetime.now(timezone.utc).isoformat(),
        "phase": phase,
        "exception_type": type(exc).__name__,
        "exception_message_sha256": hashlib.sha256(
            str(exc).encode("utf-8", errors="replace")
        ).hexdigest(),
        "exception_message_redacted": True,
        "evidence_root": str(run_root),
        "no_retry": True,
        "next_control_not_run_if_prior_gate_failed": True,
    }


def _persist_task106_failure(run_root: Path, exc: Exception, phase: str) -> bool:
    """Persist a phase-labelled failure marker exclusively; never replace evidence."""
    try:
        _write_exclusive(run_root / "TASK106_FAILURE.json",
                         _task106_failure_record(run_root, exc, phase))
    except FileExistsError:
        return False
    return True


def _write_replace(path: Path, value: Mapping[str, Any]) -> None:
    temp = path.with_name(f".{path.name}.{uuid.uuid4().hex}.tmp")
    fd = os.open(temp, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as handle:
            json.dump(value, handle, ensure_ascii=False, sort_keys=True, indent=2)
            handle.write("\n")
            handle.flush()
            os.fsync(handle.fileno())
        os.replace(temp, path)
        _fsync_dir(path.parent)
    except Exception:
        try:
            temp.unlink(missing_ok=True)
        except OSError:
            pass
        raise


def _fsync_dir(path: Path) -> None:
    fd = os.open(path, os.O_RDONLY | getattr(os, "O_DIRECTORY", 0))
    try:
        os.fsync(fd)
    finally:
        os.close(fd)


def _runtime_files(repo_root: Path) -> list[Path]:
    return (
        [repo_root / "scripts/task106_real_env_smoke.py"]
        + sorted((repo_root / "src/terminal_rlsd").glob("*.py"))
        + [
            repo_root / "patches/skyrl_fc591709_task104_interaction_recorder.patch",
            repo_root / "patches/skyrl_fc591709_task105_generator_completion.patch",
            repo_root / "patches/skyrl_fc591709_task105_result_finalizer.patch",
        ]
    )


def _runtime_bundle_identity(repo_root: Path) -> tuple[str, list[dict[str, str]]]:
    entries = []
    for path in _runtime_files(repo_root):
        if not path.is_file():
            raise GateError(f"missing runtime source file: {path.name}")
        entries.append({"path": path.relative_to(repo_root).as_posix(), "sha256": sha256_file(path)})
    canonical = "\n".join(f"{entry['sha256']}  {entry['path']}" for entry in entries).encode()
    return hashlib.sha256(canonical).hexdigest(), entries


def qualify_pinned_source(repo_root: Path, qualification_root: Path,
                          source_commit: str, code_sha: str) -> dict[str, Any]:
    if qualification_root.exists():
        raise GateError("Task106 isolated source-qualification directory already exists")
    qualification_root.mkdir(mode=0o700, parents=False)
    try:
        generator_class, previous, modules, module_name, source = _assemble_pinned_generator(
            repo_root, qualification_root / "runtime_assembly",
            lambda *args, **kwargs: (_ for _ in ()).throw(GateError("qualification must not create an environment")),
        )
        if not callable(getattr(generator_class, "agent_loop", None)):
            raise GateError("staged pinned generator does not expose agent_loop")
        patched_sha = sha256_file(source)
        _restore_modules(previous, modules)
        sys.modules.pop(module_name, None)
        return {
            "status": "PASS",
            "upstream_commit": EXPECTED_SKYRL_COMMIT,
            "upstream_sha256": EXPECTED_SKYRL_SHA256,
            "patched_agent_loop_sha256": patched_sha,
            "source_commit": source_commit,
            "runtime_bundle_sha256": code_sha,
            "qualification_directory": str(qualification_root),
            "environment_instances_started": 0,
            "model_loads": 0,
            "inference_calls": 0,
        }
    except Exception:
        # Preserve the exact isolated qualification directory for diagnosis.
        raise


def _install_minimal_skyrl_stubs(env_factory):
    def module(name: str, *, package: bool = False):
        obj = types.ModuleType(name)
        if package:
            obj.__path__ = []  # type: ignore[attr-defined]
        return obj

    gym = module("skyrl_gym", package=True)
    gym.make = env_factory
    gym_envs = module("skyrl_gym.envs", package=True)
    gym_base = module("skyrl_gym.envs.base_text_env")
    gym_base.BaseTextEnvStepOutput = dict

    class BaseTextEnv:
        def __init__(self):
            self.turns = 0

    gym_base.BaseTextEnv = BaseTextEnv
    gym.envs = gym_envs
    gym_envs.base_text_env = gym_base
    train = module("skyrl_train", package=True)
    generators = module("skyrl_train.generators", package=True)
    generator_base = module("skyrl_train.generators.base")
    generator_base.GeneratorInterface = type("GeneratorInterface", (), {})
    generator_base.GeneratorInput = dict
    generator_base.GeneratorOutput = dict
    inference = module("skyrl_train.inference_engines", package=True)
    client_module = module("skyrl_train.inference_engines.inference_engine_client")
    client_module.InferenceEngineClient = type("InferenceEngineClient", (), {})
    inference_base = module("skyrl_train.inference_engines.base")

    class InferenceEngineInput:
        def __init__(self, **kwargs):
            self.__dict__.update(kwargs)

    inference_base.InferenceEngineInput = InferenceEngineInput
    inference_base.ConversationType = list
    utils = module("skyrl_train.generators.utils")
    utils.get_custom_chat_template = lambda model_name: "task106-no-model-template"
    utils.get_generation_prompt_ids = lambda tokenizer: [9001]
    omega = module("omegaconf")

    class Config(dict):
        def __getattr__(self, name):
            try:
                return self[name]
            except KeyError as exc:
                raise AttributeError(name) from exc

    omega.DictConfig = Config
    tqdm = module("tqdm", package=True)
    tqdm_asyncio = module("tqdm.asyncio")
    tqdm_asyncio.tqdm = types.SimpleNamespace(gather=None)
    tqdm.asyncio = tqdm_asyncio
    train.generators = generators
    generators.base = generator_base
    generators.utils = utils
    train.inference_engines = inference
    inference.inference_engine_client = client_module
    inference.base = inference_base
    modules = {
        "skyrl_gym": gym,
        "skyrl_gym.envs": gym_envs,
        "skyrl_gym.envs.base_text_env": gym_base,
        "skyrl_train": train,
        "skyrl_train.generators": generators,
        "skyrl_train.generators.base": generator_base,
        "skyrl_train.generators.utils": utils,
        "skyrl_train.inference_engines": inference,
        "skyrl_train.inference_engines.inference_engine_client": client_module,
        "skyrl_train.inference_engines.base": inference_base,
        "omegaconf": omega,
        "tqdm": tqdm,
        "tqdm.asyncio": tqdm_asyncio,
    }
    previous = {name: sys.modules.get(name) for name in modules}
    sys.modules.update(modules)
    return previous, modules


class _Config(dict):
    def __getattr__(self, name):
        try:
            return self[name]
        except KeyError as exc:
            raise AttributeError(name) from exc


def _restore_modules(previous: Mapping[str, Any], modules: Mapping[str, Any]) -> None:
    for name in modules:
        if previous[name] is None:
            sys.modules.pop(name, None)
        else:
            sys.modules[name] = previous[name]


class _NoModelTokenizer:
    eos_token = "<eos>"
    eos_token_id = 2

    @staticmethod
    def _serialize(messages):
        return "".join(f"<{item['role']}>{item['content']}" for item in messages)

    @staticmethod
    def encode(text, add_special_tokens=False):
        return [10 + ord(char) for char in text]

    def apply_chat_template(self, messages, *, tokenize, return_dict=False, **kwargs):
        serialized = self._serialize(messages)
        ids = self.encode(serialized)
        if return_dict:
            return {"input_ids": ids, "assistant_masks": [1] * len(ids)}
        return ids if tokenize else serialized


class _DeterministicInferenceClient:
    def __init__(self, responses):
        self.responses = list(responses)
        self.requests: list[dict[str, Any]] = []

    async def generate(self, engine_input):
        if not self.responses:
            raise GateError("fake inference client received an unexpected extra request")
        request = {
            "prompts": copy.deepcopy(engine_input.prompts),
            "trajectory_ids": copy.deepcopy(engine_input.trajectory_ids),
            "sampling_params": copy.deepcopy(engine_input.sampling_params),
        }
        self.requests.append(request)
        return {"responses": [self.responses.pop(0)], "stop_reasons": ["stop"]}


def _assemble_pinned_generator(repo_root: Path, assembly: Path, env_factory,
                              phase_callback=None, phase: str = "runtime_assembly"):
    _set_phase(phase_callback, phase)
    if os.path.lexists(assembly):
        raise GateError("runtime assembly directory already exists; refusing reuse")
    if not PINNED_SKYRL_SOURCE.is_file() or sha256_file(PINNED_SKYRL_SOURCE) != EXPECTED_SKYRL_SHA256:
        raise GateError("cached pinned SkyRL source missing or hash mismatch")
    skyrl_file = assembly / SKYRL_RELATIVE
    try:
        assembly.mkdir(mode=0o700, parents=False, exist_ok=False)
    except FileExistsError as exc:
        raise GateError("runtime assembly directory was concurrently occupied") from exc
    try:
        skyrl_file.parent.mkdir(parents=True, mode=0o700, exist_ok=False)
    except FileExistsError as exc:
        raise GateError("runtime assembly source directory already exists; refusing reuse") from exc
    shutil.copyfile(PINNED_SKYRL_SOURCE, skyrl_file)
    if sha256_file(skyrl_file) != EXPECTED_SKYRL_SHA256:
        raise GateError("staged pinned SkyRL copy hash mismatch")
    subprocess.run(["git", "init", "--quiet"], cwd=assembly, check=True, capture_output=True)
    patch_names = (
        "skyrl_fc591709_task104_interaction_recorder.patch",
        "skyrl_fc591709_task105_generator_completion.patch",
        "skyrl_fc591709_task105_result_finalizer.patch",
    )
    for patch_name in patch_names:
        patch_path = repo_root / "patches" / patch_name
        for flag in ("--check",):
            checked = subprocess.run(["git", "apply", flag, str(patch_path)], cwd=assembly,
                                     capture_output=True, text=True, check=False)
            if checked.returncode:
                raise GateError(f"pinned SkyRL patch context mismatch: {patch_name}")
        applied = subprocess.run(["git", "apply", str(patch_path)], cwd=assembly,
                                 capture_output=True, text=True, check=False)
        if applied.returncode:
            raise GateError(f"pinned SkyRL patch failed to apply: {patch_name}")
    diff_check = subprocess.run(["git", "diff", "--check"], cwd=assembly,
                                capture_output=True, text=True, check=False)
    if diff_check.returncode:
        raise GateError("patched pinned SkyRL diff has whitespace errors")
    previous, modules = _install_minimal_skyrl_stubs(env_factory)
    module_name = f"task106_pinned_skyrl_{uuid.uuid4().hex}"
    spec = importlib.util.spec_from_file_location(module_name, skyrl_file)
    if spec is None or spec.loader is None:
        _restore_modules(previous, modules)
        raise GateError("cannot import the staged pinned SkyRL generator")
    generator_module = importlib.util.module_from_spec(spec)
    sys.modules[module_name] = generator_module
    try:
        spec.loader.exec_module(generator_module)
    except Exception:
        _restore_modules(previous, modules)
        sys.modules.pop(module_name, None)
        raise
    return generator_module.SkyRLGymGenerator, previous, modules, module_name, skyrl_file


def _verify_receipt(path: Path, *, expected_reward: float, expected_command_sha256: str | None,
                    client: _DeterministicInferenceClient,
                    expected_run_id: str = TASK106_RUN_ID) -> dict[str, Any]:
    if not path.is_file():
        raise GateError("interaction receipt is missing")
    lines = path.read_text(encoding="utf-8").splitlines()
    events = [json.loads(line) for line in lines]
    if not events:
        raise GateError("interaction receipt is empty")
    previous = None
    for index, event in enumerate(events):
        if event.get("event_index") != index or event.get("previous_event_sha256") != previous:
            raise GateError("interaction receipt hash-chain index/link mismatch")
        claimed_hash = event.get("event_sha256")
        base = {key: value for key, value in event.items() if key != "event_sha256"}
        actual_hash = hashlib.sha256(canonical_json(base)).hexdigest()
        if claimed_hash != actual_hash:
            raise GateError("interaction receipt event hash mismatch")
        previous = claimed_hash
    types_seen = [event.get("event_type") for event in events]
    event_identities = [event.get("identity") for event in events]
    if any(not isinstance(identity, dict) for identity in event_identities):
        raise GateError("receipt event lacks its episode identity")
    identity = event_identities[0]
    if (identity.get("task_id") != TASK_ID
            or identity.get("run_id") != expected_run_id
            or any(item != identity for item in event_identities)):
        raise GateError("receipt event identities are inconsistent or not bound to the expected run")
    request_trajectory_ids = {
        trajectory_id
        for request in client.requests
        for trajectory_id in request.get("trajectory_ids", [])
    }
    if len(request_trajectory_ids) != 1 or identity.get("trajectory_id") not in request_trajectory_ids:
        raise GateError("receipt identity does not match actual generator trajectory ID")
    if types_seen.count("generator_result_completed") != 1 or types_seen[-1] != "generator_result_completed":
        raise GateError("receipt lacks a terminal generator-result completion event")
    if "generator_result_aborted" in types_seen:
        raise GateError("aborted receipt cannot be accepted as complete")
    verifier_events = [event for event in events if event.get("event_type") == "verifier_result"]
    if len(verifier_events) != 1:
        raise GateError("receipt must contain exactly one real Verifier result")
    verifier = verifier_events[0]["payload"]
    if verifier.get("status") != "COMPLETED" or not verifier.get("evidence_origin"):
        raise GateError("receipt does not bind a completed Verifier result and evidence origin")
    reward_entry = verifier.get("result", {}).get("reward", {})
    if reward_entry.get("status") != "AVAILABLE" or reward_entry.get("value") != expected_reward:
        raise GateError("real Verifier reward differs from expected control outcome")
    hidden = verifier.get("hidden_assertions", {})
    if hidden.get("status") != "NOT_EXPOSED":
        raise GateError("hidden verifier assertions were not explicitly marked NOT_EXPOSED")
    model_inputs = [event["payload"] for event in events if event.get("event_type") == "model_input"]
    if len(model_inputs) != len(client.requests):
        raise GateError("persisted model input count differs from actual inference calls")
    for event_payload, request in zip(model_inputs, client.requests):
        if event_payload.get("input_kind") != "conversation" or event_payload.get("model_input") != request:
            raise GateError("persisted model input differs from actual fake-inference request")
    feedback_events = [event["payload"] for event in events if event.get("event_type") == "generator_feedback"]
    tool_events = [event["payload"] for event in events if event.get("event_type") == "tool_feedback"]
    if len(tool_events) != len(feedback_events):
        raise GateError("tool feedback and generator feedback event counts differ")
    for tool_event, generator_event in zip(tool_events, feedback_events):
        next_observation = tool_event.get("next_observation", {}).get("value")
        if next_observation != generator_event.get("observation"):
            raise GateError("TermiGen feedback differs from the exact observation persisted by SkyRL")
        if tool_event.get("next_observation_sha256") != sha256_json(next_observation):
            raise GateError("tool observation SHA does not match persisted observation")
    if len(client.requests) > 1:
        second_prompt = client.requests[1]["prompts"][0]
        if second_prompt[-1:] != feedback_events[0].get("observation"):
            raise GateError("next generator input did not contain the exact prior observation")
    actions = [event["payload"] for event in events if event.get("event_type") == "assistant_action"]
    command_actions = [action for action in actions if action.get("parser_result", {}).get("action_type") == "command"]
    if expected_command_sha256 is None:
        if command_actions or any(event.get("tool_status") == "EXECUTED" for event in tool_events):
            raise GateError("pristine negative control unexpectedly executed a task command")
    else:
        if len(command_actions) != 1:
            raise GateError("reference control must execute exactly one certified command")
        command = command_actions[0].get("parser_result", {}).get("command")
        if hashlib.sha256(str(command).encode("utf-8")).hexdigest() != expected_command_sha256:
            raise GateError("executed command differs from certified reference action")
        executed_feedback = [event for event in tool_events if event.get("tool_status") == "EXECUTED"]
        if len(executed_feedback) != 1:
            raise GateError("reference control did not persist exactly one actual tool result")
        for field in ("stdout", "stderr", "returncode", "timed_out", "command", "cwd"):
            if field not in executed_feedback[0]:
                raise GateError(f"actual tool feedback omitted required field: {field}")
        for field in ("stdout", "stderr", "returncode", "timed_out", "command"):
            if executed_feedback[0][field].get("status") != "AVAILABLE":
                raise GateError(f"actual tool feedback did not capture field: {field}")
    completion = events[-1]["payload"]
    completed_reward = completion.get("reward", {}).get("value")
    if completed_reward != expected_reward or completion.get("environment_done", {}).get("value") is not True:
        raise GateError("generator completion does not bind to completed environment/verifier result")
    tool_summary = None
    executed = [event for event in tool_events if event.get("tool_status") == "EXECUTED"]
    if executed:
        item = executed[0]
        def value(field):
            wrapped = item.get(field, {})
            return wrapped.get("value") if wrapped.get("status") == "AVAILABLE" else None
        stdout = value("stdout")
        stderr = value("stderr")
        observation = item.get("next_observation", {}).get("value")
        tool_summary = {
            "command_sha256": hashlib.sha256(str(value("command")).encode("utf-8")).hexdigest(),
            "stdout_sha256": hashlib.sha256(str(stdout).encode("utf-8")).hexdigest(),
            "stdout_char_count": len(str(stdout)),
            "stderr_sha256": hashlib.sha256(str(stderr).encode("utf-8")).hexdigest(),
            "stderr_char_count": len(str(stderr)),
            "returncode": value("returncode"),
            "timed_out": value("timed_out"),
            "cwd_status": item.get("cwd", {}).get("status", "UNKNOWN"),
            "observation_sha256": sha256_json(observation),
            "observation_matches_generator_feedback": True,
        }
    verifier_result = verifier.get("result", {})
    def verifier_value(name):
        field = verifier_result.get(name, {})
        return field.get("value") if isinstance(field, dict) and field.get("status") == "AVAILABLE" else None
    verifier_stdout = verifier_value("stdout")
    verifier_stderr = verifier_value("stderr")
    return {
        "receipt_sha256": sha256_file(path),
        "event_count": len(events),
        "event_types": types_seen,
        "inference_request_count": len(client.requests),
        "tool_command_count": len(command_actions),
        "verifier_status": verifier.get("status"),
        "verifier_evidence_origin": verifier.get("evidence_origin"),
        "verifier_reward": expected_reward,
        "verifier_returncode": verifier_value("returncode"),
        "verifier_stdout_sha256": hashlib.sha256(str(verifier_stdout).encode("utf-8")).hexdigest()
        if verifier_stdout is not None else None,
        "verifier_stderr_sha256": hashlib.sha256(str(verifier_stderr).encode("utf-8")).hexdigest()
        if verifier_stderr is not None else None,
        "tool_feedback_summary": tool_summary,
        "cwd_observability": "NOT_CAPTURED_BY_TASK105_WRAPPER",
        "completion_event_valid": True,
        "hash_chain_valid": True,
        "raw_receipt_path": str(path),
    }


def _make_control_generator(repo_root: Path, run_root: Path, control: str, row: dict[str, Any],
                            responses: list[str], source_commit: str, code_sha: str,
                            phase_callback=None, run_id: str = TASK106_RUN_ID):
    paths = _control_paths(run_root, control)
    _set_phase(phase_callback, f"{control}.validate_output_paths")
    _require_fresh_control_paths(paths)
    from terminal_rlsd.termigen_skyrl_env import TermiGenSkyRLEnv

    _create_control_root(paths)
    control_root = paths["control_root"]
    receipts = paths["receipts"]
    runtime_root = paths["runtime_root"]
    _set_phase(phase_callback, f"{control}.create_private_runtime_dirs")
    runtime_root.mkdir(parents=False, exist_ok=False, mode=0o700)
    receipts.mkdir(parents=False, exist_ok=False, mode=0o700)
    private_cache = paths["private_cache"]
    _set_phase(phase_callback, f"{control}.copy_private_cache")
    shutil.copytree(FROZEN_UV_CACHE, private_cache, symlinks=True)
    if not private_cache.is_dir() or _tree_size(private_cache) > 100 * 1024**2:
        raise GateError("private copy of frozen UV cache is invalid or exceeds budget")
    if bind_tree_sha256(private_cache) != bind_tree_sha256(FROZEN_UV_CACHE):
        raise GateError("private UV cache copy differs from frozen seed")
    private_logs = paths["private_logs"]
    _set_phase(phase_callback, f"{control}.create_private_logs")
    private_logs.mkdir(mode=0o700)
    apptainer_dirs = {
        name: paths[name] for name in ("apptainer_cache", "apptainer_tmp", "apptainer_config")
    }
    _set_phase(phase_callback, f"{control}.create_apptainer_dirs")
    for path in apptainer_dirs.values():
        path.mkdir(mode=0o700)
    info = row["extra_info"]
    binds = []
    for raw in info.get("instance_binds", []):
        src, target, mode = _split_bind(str(raw))
        if Path(src) == FROZEN_UV_CACHE:
            src = str(private_cache)
        elif Path(src) == FROZEN_RELAY_LOGS:
            src = str(private_logs)
        elif mode == "rw":
            raise GateError("refusing an unrecognized shared writable bind")
        binds.append(f"{src}:{target}:{mode}")
    task_info = {
        key: info[key] for key in (
            "task_id", "task_instruction", "sif_path", "sif_sha256", "tests_path",
            "source_commit", "apptainer_path", "agent_timeout_sec", "verifier_timeout_sec",
            "instance_environment",
        ) if key in info
    }
    task_info.update({
        "runtime_root": str(runtime_root),
        "instance_binds": binds,
        "journal_path": str(control_root / "terminal_env_journal.jsonl"),
        "effective_seed": 17,
        "rollout_slot": 0 if control == "pristine_negative" else 1,
        "screen_rank": -1,
    })
    env_class = row["env_class"]
    identity_base = {
        "run_id": run_id,
        "task_id": TASK_ID,
        "seed": 17,
        "slot_id": 0 if control == "pristine_negative" else 1,
        "environment": {"env_class": env_class, "sif_sha256": EXPECTED_SIF_SHA256,
                        "verifier_sha256": EXPECTED_TESTS_TREE_SHA256},
        "code": {"source_commit": source_commit, "source_sha256": code_sha,
                 "parser_source": "terminal_rlsd.termigen_skyrl_env.extract_terminal_action",
                 "parser_sha256": sha256_file(repo_root / "src/terminal_rlsd/termigen_skyrl_env.py")},
        "runtime_assembly": {"control": control,
                             "root": str(paths["runtime_assembly"].resolve(strict=False))},
        "control_runtime_paths": {
            key: str(value.resolve(strict=False))
            for key, value in paths.items()
            if key not in {"controls_root", "control_root"}
        },
    }
    env_extras = {
        "extra_info": task_info,
        "interaction_evidence": {"directory": str(receipts), "identity": identity_base},
        "max_turns": 8,
    }
    environments = []

    def make_env(actual_env_class, *, env_config, extras):
        if actual_env_class != env_class:
            raise GateError("pinned generator requested an unexpected environment class")
        environment = TermiGenSkyRLEnv(extras=extras)
        environments.append(environment)
        return environment

    generator_class, previous, modules, module_name, patched_source = _assemble_pinned_generator(
        repo_root, paths["runtime_assembly"], make_env,
        phase_callback=phase_callback, phase=f"{control}.runtime_assembly",
    )
    _set_phase(phase_callback, f"{control}.generator_initialization")
    from types import SimpleNamespace
    config = _Config({
        "max_turns": 8,
        "batched": False,
        "use_conversation_multi_turn": True,
        "sampling_params": SimpleNamespace(max_generate_length=4096),
        "max_input_length": 8192,
        "zero_reward_on_non_stop": False,
    })
    gym_config = _Config({"max_env_workers": 0})
    client = _DeterministicInferenceClient(responses)
    generator = generator_class(config, gym_config, client, _NoModelTokenizer(), model_name="task106-no-model")
    prompt = row["prompt"]
    return generator, client, environments, env_extras, prompt, previous, modules, module_name, patched_source


def _run_control(repo_root: Path, run_root: Path, control: str, row: dict[str, Any],
                 responses: list[str], expected_reward: float, expected_command_sha256: str | None,
                 source_commit: str, code_sha: str, expected_patched_sha: str,
                 phase_callback=None, run_id: str = TASK106_RUN_ID) -> dict[str, Any]:
    _set_phase(phase_callback, f"{control}.generator_setup")
    pieces = _make_control_generator(repo_root, run_root, control, row, responses,
                                     source_commit, code_sha, phase_callback=phase_callback,
                                     run_id=run_id)
    generator, client, environments, extras, prompt, previous, modules, module_name, patched_source = pieces
    _set_phase(phase_callback, f"{control}.verify_qualified_runtime_identity")
    if sha256_file(patched_source) != expected_patched_sha:
        _restore_modules(previous, modules)
        sys.modules.pop(module_name, None)
        raise GateError("runtime-assembled SkyRL generator differs from qualified CPU source")
    paths = _control_paths(run_root, control)
    apptainer_env = {
        "APPTAINER_CACHEDIR": str(paths["apptainer_cache"]),
        "APPTAINER_TMPDIR": str(paths["apptainer_tmp"]),
        "APPTAINER_CONFIGDIR": str(paths["apptainer_config"]),
    }
    previous_apptainer_env = {name: os.environ.get(name) for name in apptainer_env}
    os.environ.update(apptainer_env)
    try:
        _set_phase(phase_callback, f"{control}.agent_loop")
        result = asyncio.run(generator.agent_loop(
            prompt,
            row["env_class"],
            extras,
            max_tokens=4096,
            max_input_length=8192,
            sampling_params={"temperature": 0.0, "top_p": 1.0},
        ))
        response_ids, reward, stop_reason, loss_mask, prompt_ids = result
        if client.responses:
            raise GateError("pinned generator returned before consuming the authorized response sequence")
        if not environments:
            raise GateError("pinned generator did not instantiate the real TermiGen adapter")
        if len(environments) != 1 or environments[0].adapter is None:
            raise GateError("control must use exactly one real TermiGen adapter")
        if environments[0].adapter.active:
            environments[0].close()
            raise GateError("owned TermiGen instance remained active after generator completion")
        if float(reward) != expected_reward:
            raise GateError("TermiGen returned unexpected control reward")
        _set_phase(phase_callback, f"{control}.receipt_validation")
        trajectory_ids = {request["trajectory_ids"][0] for request in client.requests}
        if len(trajectory_ids) != 1:
            raise GateError("one environment episode used inconsistent trajectory identities")
        trajectory_id = next(iter(trajectory_ids))
        if trajectory_id == REFERENCE_ROLLOUT_ID:
            raise GateError("Task106 generated trajectory reused the historical reference UID")
        receipt_path = run_root / "controls" / control / "receipts" / f"episode_{trajectory_id}.jsonl"
        receipt = _verify_receipt(receipt_path, expected_reward=expected_reward,
                                  expected_command_sha256=expected_command_sha256, client=client,
                                  expected_run_id=run_id)
        if len(response_ids) != len(loss_mask):
            raise GateError("pinned SkyRL returned response IDs/mask length mismatch")
        receipt.update({
            "control": control,
            "trajectory_id": trajectory_id,
            "stop_reason": stop_reason,
            "response_token_count": len(response_ids),
            "response_token_ids_sha256": sha256_json([int(value) for value in response_ids]),
            "loss_mask_count": len(loss_mask),
            "loss_mask_sha256": sha256_json([int(value) for value in loss_mask]),
            "prompt_token_count": len(prompt_ids),
            "prompt_token_ids_sha256": sha256_json([int(value) for value in prompt_ids]),
            "patched_skyrl_source_sha256": sha256_file(patched_source),
        })
        return receipt
    except Exception:
        for env in environments:
            try:
                if env.adapter is not None and env.adapter.active:
                    env.close()
            except Exception:
                pass
        raise
    finally:
        _restore_modules(previous, modules)
        sys.modules.pop(module_name, None)
        for name, value in previous_apptainer_env.items():
            if value is None:
                os.environ.pop(name, None)
            else:
                os.environ[name] = value


def launch(repo_root: Path, source_commit: str) -> dict[str, Any]:
    gate = preflight()
    code_sha, runtime_entries = _runtime_bundle_identity(repo_root)
    if not source_commit or len(source_commit) < 7:
        raise GateError("exact Task106 GitHub commit is required for run identity")
    manifest_path = repo_root / "handoff/task106/RUNTIME_SHA256SUMS.txt"
    if not manifest_path.is_file():
        raise GateError("runtime SHA256 manifest is missing")
    expected = {}
    for line in manifest_path.read_text(encoding="utf-8").splitlines():
        if not line.strip():
            continue
        digest, path = line.split("  ", 1)
        expected[path] = digest
    observed = {entry["path"]: entry["sha256"] for entry in runtime_entries}
    if any(expected.get(path) != digest for path, digest in observed.items()):
        raise GateError("Task106 runtime source files differ from committed hash manifest")
    if QUALIFICATION_ROOT.exists():
        qualification_path = QUALIFICATION_ROOT / "TASK106_QUALIFICATION.json"
        if not qualification_path.is_file():
            raise GateError("pre-existing Task106 qualification directory lacks a PASS record")
        qualification = json.loads(qualification_path.read_text(encoding="utf-8"))
        if (qualification.get("status") != "PASS"
                or qualification.get("source_commit") != source_commit
                or qualification.get("runtime_bundle_sha256") != code_sha
                or qualification.get("patched_agent_loop_sha256") is None):
            raise GateError("existing Task106 CPU qualification does not bind to this source")
        qualified_source = QUALIFICATION_ROOT / "runtime_assembly" / SKYRL_RELATIVE
        if not qualified_source.is_file() or sha256_file(qualified_source) != qualification["patched_agent_loop_sha256"]:
            raise GateError("qualified pinned SkyRL source changed after CPU qualification")
    else:
        qualification = qualify_pinned_source(repo_root, QUALIFICATION_ROOT, source_commit, code_sha)
        _write_exclusive(QUALIFICATION_ROOT / "TASK106_QUALIFICATION.json", qualification)
    row = _load_task_row()
    responses, _ = _load_certified_reference()
    _validate_live_inputs(gate)
    # No directory or claim is created until every read-only gate above passes.
    os.umask(0o077)
    RUN_ROOT.mkdir(mode=0o700, parents=False, exist_ok=False)
    claim = {
        "schema": "task106_one_shot_environment_smoke_v1",
        "created_at_utc": datetime.now(timezone.utc).isoformat(),
        "status": "CONSUMED",
        "github_source_commit": source_commit,
        "runtime_bundle_sha256": code_sha,
        "pinned_skyrl_qualification": qualification,
        "runtime_files": runtime_entries,
        "frozen_preflight": gate,
        "budget": {"tasks": 1, "instances_max": 2, "pristine_negative": 1,
                   "certified_reference_positive": 1, "retries": 0,
                   "model_loads": 0, "api_calls": 0, "gpu": 0,
                   "training": 0, "formal_evaluation": 0},
    }
    _write_exclusive(RUN_ROOT / "TASK106_EXECUTION_CLAIM.json", claim)
    _write_exclusive(RUN_ROOT / "TASK106_PREFLIGHT.json", gate)
    current_phase = "post_claim.initialize"

    def record_phase(value: str) -> None:
        nonlocal current_phase
        current_phase = value

    try:
        record_phase("post_claim.verify_frozen_inputs")
        _require_sha(TASK86_MANIFEST, EXPECTED_TASK86_MANIFEST_SHA256, "Task86 split manifest")
        _require_sha(TASK86_SCHEDULE, EXPECTED_SCHEDULE_SHA256, "Task86 schedule")
        _require_sha(TASK83_PROVENANCE, EXPECTED_TASK83_PROVENANCE_SHA256, "Task83 provenance")
        # The pristine control runs first and must return reward 0.  No task action
        # is sent; failure here prevents the positive control from running.
        pristine = _run_control(
            repo_root, RUN_ROOT, "pristine_negative", row,
            ["<action>done</action>"], 0.0, None, source_commit, code_sha,
            qualification["patched_agent_loop_sha256"], phase_callback=record_phase,
        )
        record_phase("pristine_negative.persist_control_result")
        _write_exclusive(RUN_ROOT / "controls/pristine_negative/CONTROL_RESULT.json", pristine)
        record_phase("post_pristine.verify_live_inputs_and_runtime_identity")
        _validate_live_inputs(gate)
        current_code_sha, _ = _runtime_bundle_identity(repo_root)
        if current_code_sha != code_sha:
            raise GateError("Task106 runtime code changed before the reference control")
        # Only after pristine identity, receipt, chain, and reward all pass do we
        # consume the authenticated Task83 reference sequence exactly once.
        reference = _run_control(
            repo_root, RUN_ROOT, "certified_reference_positive", row,
            responses, 1.0, EXPECTED_REFERENCE_COMMAND_SHA256, source_commit, code_sha,
            qualification["patched_agent_loop_sha256"], phase_callback=record_phase,
        )
        record_phase("certified_reference_positive.persist_control_result")
        if pristine["trajectory_id"] == reference["trajectory_id"]:
            raise GateError("pristine/reference controls reused a rollout UID")
        _write_exclusive(RUN_ROOT / "controls/certified_reference_positive/CONTROL_RESULT.json", reference)
        final = {
            "status": "PASS",
            "task_id": TASK_ID,
            "run_root": str(RUN_ROOT),
            "task86_train_order": gate["train_order"],
            "split_manifest_sha256": gate["split_manifest_sha256"],
            "sif_sha256": gate["sif_sha256"],
            "task_tree_sha256": gate["task_tree_sha256"],
            "verifier_tree_sha256": gate["verifier_tree_sha256"],
            "source_commit": source_commit,
            "runtime_bundle_sha256": code_sha,
            "patched_skyrl_agent_loop_sha256": qualification["patched_agent_loop_sha256"],
            "pristine_negative": pristine,
            "certified_reference_positive": reference,
            "model_loads": 0,
            "api_requests": 0,
            "real_model_inference_requests": 0,
            "fake_generator_requests": pristine["inference_request_count"] + reference["inference_request_count"],
            "gpu": 0,
            "training_updates": 0,
            "dev40_or_formal_evaluation": 0,
            "raw_evidence_policy": "private_server_only_not_uploaded_to_GitHub",
        }
        _write_exclusive(RUN_ROOT / "TASK106_SUMMARY.json", final)
        return final
    except Exception as exc:
        _persist_task106_failure(RUN_ROOT, exc, current_phase)
        raise


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--mode", choices=("preflight", "qualify", "launch"), required=True)
    parser.add_argument("--source-commit", default="")
    args = parser.parse_args()
    repo_root = Path(__file__).resolve().parents[1]
    try:
        if args.mode == "preflight":
            result = preflight()
        elif args.mode == "qualify":
            gate = preflight()
            if not args.source_commit or len(args.source_commit) < 7:
                raise GateError("exact Task106 GitHub commit is required for source qualification")
            code_sha, runtime_entries = _runtime_bundle_identity(repo_root)
            manifest_path = repo_root / "handoff/task106/RUNTIME_SHA256SUMS.txt"
            if not manifest_path.is_file():
                raise GateError("runtime SHA256 manifest is missing")
            expected = {}
            for line in manifest_path.read_text(encoding="utf-8").splitlines():
                if line.strip():
                    digest, path = line.split("  ", 1)
                    expected[path] = digest
            observed = {entry["path"]: entry["sha256"] for entry in runtime_entries}
            if any(expected.get(path) != digest for path, digest in observed.items()):
                raise GateError("Task106 runtime source files differ from committed hash manifest")
            if QUALIFICATION_ROOT.exists():
                raise GateError("qualification directory already exists; refusing requalification")
            source_result = qualify_pinned_source(repo_root, QUALIFICATION_ROOT,
                                                   args.source_commit, code_sha)
            _write_exclusive(QUALIFICATION_ROOT / "TASK106_QUALIFICATION.json", source_result)
            result = {"status": "PASS", "preflight": gate, **source_result}
        else:
            result = launch(repo_root, args.source_commit)
        print(json.dumps(result, ensure_ascii=False, sort_keys=True))
        return 0
    except Exception as exc:
        # Never print prompts, commands, raw stdout/stderr, or credentials.
        print(json.dumps({
            "status": "BLOCKED" if isinstance(exc, GateError) else "FAILED",
            "exception_type": type(exc).__name__,
            "message_sha256": hashlib.sha256(str(exc).encode("utf-8", errors="replace")).hexdigest(),
            "message_redacted": True,
        }, sort_keys=True))
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
