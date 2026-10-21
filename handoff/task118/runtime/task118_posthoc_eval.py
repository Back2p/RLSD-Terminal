#!/usr/bin/env python3
"""One-shot Task118 evaluation of the post-hoc SFT merge candidate.

The frozen Task86 N20 evaluator core is imported unchanged.  This adapter only
binds the Task117 candidate, the already-frozen DEV40 manifest, and a fresh
one-shot claim.  Preflight is model-free; only ``--mode launch`` may load the
candidate in vLLM and run the 40 frozen slots.
"""
from __future__ import annotations

import argparse
import csv
import hashlib
import importlib.metadata
import importlib.util
import json
import math
import os
import re
import shutil
import subprocess
import sys
import time
from pathlib import Path
from typing import Any


TASK86_ROOT = Path("/mnt/data/ywj/task86_sft_grpo_20261018")
TASK118_ROOT = Path("/mnt/data/ywj/task118_posthoc_sft_dev40_20261021")
TASK117_ROOT = Path("/mnt/data/ywj/task117_posthoc_cpu_merge_20261021")
M0_ROOT = Path("/mnt/data/ywj/task83_sft_cpu_audit_20261017/cpu_impl/status/sft_candidate1_qwen3_8b_merged_seed17")
M2_ROOT = TASK86_ROOT / "models/m2_terminal_sft_recovery03"
M3_ROOT = TASK86_ROOT / "runs/grpo_sft_m2_seed17_raychildfix_20261018/exports/global_step_6/policy"
CANDIDATE_ROOT = TASK117_ROOT / "models/M2_POSTHOC_CANDIDATE"

HARNESS_PATH = TASK86_ROOT / "cpu_templatefix_m0m2_eval_25f732e/task86_paired_eval.py"
HARNESS_SHA256 = "3807279904802829709846ed27d7f085ebf054f167e12ee86e018764e03e24f4"
FROZEN_MANIFEST_PATH = TASK86_ROOT / "manifests/task86_m0_m2_eval_manifest_v1.json"
FROZEN_MANIFEST_SHA256 = "abe54595a3d746c5e8259169257c68f11931ad0896c3a236348651ea8d5f96d4"
N20_CORE_SHA256 = "bc0c990c4da9c7eeb97e2ebcbacba3760f8555180281b4ab3cb47764ad9bb272"
TASK117_RECEIPT_PATH = TASK117_ROOT / "status/TASK117_MERGE_RECEIPT.json"
TASK117_RECEIPT_SHA256 = "09d53fd3aa3ccbbb94dd1b5c651c028d27c394f3e8291586eb2a746f669bb3a9"
TASK116_VERDICT_SHA256 = "284379da3398c9fb18eec505a0f1470411d9915609228804294152c3f346929d"
TASK97_MANIFEST_PATH = Path("/mnt/data/ywj/task97_expanded_sft_grpo_20261019/preflight_20261019T1500Z/selected_dataset/task97_sft_data_manifest.json")
TASK97_MANIFEST_SHA256 = "f7906b76010db3ef39a328ea36092a79b76e9a204a9ac5fb0751127cb320bcd8"
M0_TREE_SHA256 = "54d03d8193142a59c7ca05cc15cf504d64bd64d52583ebb340871bb4675e43db"
CANDIDATE_TREE_SHA256 = "56cf8bc142166988e12f51a191177fef2dd70dd61701916e68a28bc638fd075e"
M0_RUN_STARTED_SHA256 = "4b15f0b0f5ca3a4a074578696de5e7de29ba082c4f604f6dc752f8eec3c8cfbe"
M0_SUMMARY_SHA256 = "67faed59ef3be2ed6889d8a2662563c0a90880aba9c92c1bca1e4fe45b4bb7be"
M0_TRAJECTORIES_SHA256 = "662589fff453b02e571eb4fa26c827c97f1cd81f243d2de2f777649ad299d899"
M2_SUMMARY_SHA256 = "277fb44a51b9c32b76517a0ec733c2d726780e17c9fe27a2d4fe1a7ba2b7e99b"
M2_TRAJECTORIES_SHA256 = "77459dddd06e8f3836f2ee1fe9f5539064d77126821063c9152c656c71fbba0d"
M3_SUMMARY_SHA256 = "c170db980de06c13769abdc06f5b94717e3fb0971e64becec975732dd3151516"
M3_TRAJECTORIES_SHA256 = "dda9fbdd7fe53c3a1be1a12f4e05cd658ee42071f39015ef93c49c81a5d878d7"
M3_PREFLIGHT_SHA256 = "65af6cd5b546c374f784e16ea611110cb5dd27d50900f8d5f2f73292ba8db3d7"
M3_CLAIM_SHA256 = "451e25436354af4181e599c20584981871f5f34f07ac5d79758baa8552eb7ab4"
M0_CONFIG_SHA256 = "f7c4eadfbbf522470667b797a3c89be2524832d2d599797248dc304fff447c30"
M2_TREE_SHA256 = "2e27af6f7052456061d120b645ce739d69bbc70b14e247fc8cdcae9efd1d11a6"
M2_CONFIG_SHA256 = "434a5e1130330ca50d8f5bf89619f0931895b19039add18aa4f612bc6e596ca4"
M3_TREE_SHA256 = "e80c0fcbcefb56170c962000354fd505bd59c820b58c3ebe1ee962469ba604ab"
M3_CONFIG_SHA256 = "a0d9d1b1b79e5632791e524a1b0e0cab0f7c3e328feb598e02c1b112658350a8"

STATUS_ROOT = TASK118_ROOT / "status/revision_02"
RUNS_ROOT = TASK118_ROOT / "runs"
RUN_ROOT = RUNS_ROOT / "M2_POSTHOC_CANDIDATE"
PREFLIGHT_PATH = STATUS_ROOT / "TASK118_PREFLIGHT.json"
CORE_PREFLIGHT_PATH = STATUS_ROOT / "TASK118_CORE_PREFLIGHT.json"
RESOURCE_PREFLIGHT_PATH = STATUS_ROOT / "TASK118_RESOURCE_PREFLIGHT.json"
RESOURCE_LAUNCH_PATH = STATUS_ROOT / "TASK118_RESOURCE_BEFORE_CLAIM.json"
CLAIM_PATH = STATUS_ROOT / "TASK118_EVAL_CLAIM.json"
FAILURE_PATH = STATUS_ROOT / "TASK118_FAILURE.json"
COMPLETION_PATH = STATUS_ROOT / "TASK118_EVAL_RECEIPT.json"
DEPLOYMENT_PATH = TASK118_ROOT / "runtime/TASK118_DEPLOYMENT.json"

CONDITION = "TASK118_M2_POSTHOC_CANDIDATE_FIXED_DEV40"
SUMMARY_STATUS = "TASK118_POSTHOC_DEV40_EVAL_COMPLETE"
SCOPE = "TASK86 repeatedly observed in-pool DEV40; development diagnostic, not external generalization"
MAX_TRAJECTORIES = 40
MAX_GENERATION_REQUESTS = 320
MAX_TURNS = 8
MAX_INPUT_TOKENS = 36_608
MAX_GENERATE_TOKENS_PER_TURN = 4_096
MAX_OUTPUT_CHARS = 20_000
DISK_RESERVATION_BYTES = 128 * 1024**3
DISK_GUARD_BYTES = 64 * 1024**3
RAM_MIN_BYTES = 128 * 1024**3
EXPECTED_GPU_UUIDS = (
    "GPU-76a1c4d1-4f62-4d52-081d-0d3406025924",
    "GPU-acf45575-d38e-c4f6-eff6-6eb5639971d7",
    "GPU-a5a1b54a-771d-5aaf-b0da-4d0d660d9c39",
    "GPU-73ef710e-5c90-9bda-cd02-40f0295154ec",
    "GPU-c864a3c2-62de-9294-0351-07ac36735d4f",
    "GPU-218deb0f-9e30-8fd0-a9e3-dd04e1962d7a",
    "GPU-dcc8a9a9-80db-18d6-12fe-535337516dc7",
    "GPU-5445fba8-bd1c-f11f-889b-280f85e7859c",
)
TOKENIZER_FILES = (
    "tokenizer.json", "tokenizer_config.json", "chat_template.jinja",
    "special_tokens_map.json", "added_tokens.json", "vocab.json", "merges.txt",
)
MODEL_EXPECTATIONS = {
    "M0": (M0_ROOT, M0_TREE_SHA256, M0_CONFIG_SHA256),
    "M2": (M2_ROOT, M2_TREE_SHA256, M2_CONFIG_SHA256),
    "M3": (M3_ROOT, M3_TREE_SHA256, M3_CONFIG_SHA256),
}
HISTORICAL_EXPECTATIONS = {
    "M0": ("TASK86_M0_EVAL_COMPLETE", 20, M0_SUMMARY_SHA256, M0_TRAJECTORIES_SHA256),
    "M2": ("TASK86_M2_EVAL_COMPLETE", 9, M2_SUMMARY_SHA256, M2_TRAJECTORIES_SHA256),
    "M3": ("TASK86_M3_EVAL_COMPLETE", 24, M3_SUMMARY_SHA256, M3_TRAJECTORIES_SHA256),
}


class Task118Error(RuntimeError):
    pass


def sha256_file(path: Path | str) -> str:
    path = Path(path)
    h = hashlib.sha256()
    with path.open("rb") as stream:
        for chunk in iter(lambda: stream.read(4 * 1024 * 1024), b""):
            h.update(chunk)
    return h.hexdigest()


def canonical_sha(value: Any) -> str:
    raw = json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=False).encode()
    return hashlib.sha256(raw).hexdigest()


def validate_fixed_python_executable(actual: str, expected: Path) -> None:
    if actual != str(expected) or not expected.is_file():
        raise Task118Error("Task118 was not invoked through the fixed Task86 Python executable path")
    try:
        same_file = os.path.samefile(actual, expected)
    except OSError as exc:
        raise Task118Error("cannot verify the fixed Task86 Python executable identity") from exc
    if not same_file:
        raise Task118Error("invoked Python executable is not the fixed Task86 runtime binary")


def write_exclusive_json(path: Path, payload: dict[str, Any]) -> str:
    path.parent.mkdir(parents=True, exist_ok=True)
    raw = (json.dumps(payload, sort_keys=True, indent=2, ensure_ascii=False) + "\n").encode()
    fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
    try:
        with os.fdopen(fd, "wb", closefd=False) as stream:
            stream.write(raw)
            stream.flush()
            os.fsync(stream.fileno())
    finally:
        os.close(fd)
    dir_fd = os.open(path.parent, os.O_RDONLY)
    try:
        os.fsync(dir_fd)
    finally:
        os.close(dir_fd)
    return hashlib.sha256(raw).hexdigest()


def load_module(path: Path, module_name: str):
    spec = importlib.util.spec_from_file_location(module_name, path)
    if spec is None or spec.loader is None:
        raise Task118Error(f"cannot import pinned module: {path}")
    module = importlib.util.module_from_spec(spec)
    sys.modules[module_name] = module
    spec.loader.exec_module(module)
    return module


def inventory(root: Path) -> tuple[str, list[dict[str, Any]], int]:
    if not root.is_dir() or root.is_symlink() or root.resolve(strict=True) != root:
        raise Task118Error(f"model root must be an absolute real directory: {root}")
    rows = []
    for path in sorted(root.rglob("*")):
        if path.is_symlink():
            raise Task118Error(f"symlink in model tree: {path}")
        if path.is_file():
            rows.append({
                "path": path.relative_to(root).as_posix(),
                "sha256": sha256_file(path),
                "size_bytes": path.stat().st_size,
            })
    digest = canonical_sha(rows)
    return digest, rows, sum(int(row["size_bytes"]) for row in rows)


def ensure_absent(paths: tuple[Path, ...]) -> None:
    for path in paths:
        if path.exists() or path.is_symlink():
            raise FileExistsError(f"Task118 one-shot path already exists; no overwrite/retry: {path}")


def _load_deployment() -> dict[str, Any]:
    if not DEPLOYMENT_PATH.is_file() or DEPLOYMENT_PATH.is_symlink():
        raise Task118Error("Task118 deployment identity file is missing")
    deployment = json.loads(DEPLOYMENT_PATH.read_text(encoding="utf-8"))
    if deployment.get("schema") != "TASK118_DEPLOYMENT_V1":
        raise Task118Error("Task118 deployment identity schema mismatch")
    if not re.fullmatch(r"[0-9a-f]{40}", str(deployment.get("source_commit", ""))):
        raise Task118Error("Task118 full source commit is not bound")
    runner_path = Path(__file__).resolve()
    if sha256_file(runner_path) != deployment.get("runner_sha256"):
        raise Task118Error("deployed Task118 runner SHA256 differs from source bundle")
    if deployment.get("branch") != "codex/task118-posthoc-sft-dev40-20261021":
        raise Task118Error("Task118 deployment branch identity mismatch")
    if deployment.get("harness_sha256") != HARNESS_SHA256 or deployment.get("n20_core_sha256") != N20_CORE_SHA256:
        raise Task118Error("deployment bundle does not pin frozen Task86 evaluator code")
    expected_deployment_fields = {
        "task117_commit": "570d172b8941ffe7e477594b482d3c15422d84fc",
        "task117_receipt_sha256": TASK117_RECEIPT_SHA256,
        "task116_verdict_sha256": TASK116_VERDICT_SHA256,
        "candidate_tree_sha256": CANDIDATE_TREE_SHA256,
        "m0_tree_sha256": M0_TREE_SHA256,
        "task97_manifest_sha256": TASK97_MANIFEST_SHA256,
        "task86_manifest_sha256": FROZEN_MANIFEST_SHA256,
    }
    if any(deployment.get(key) != value for key, value in expected_deployment_fields.items()):
        raise Task118Error("Task118 deployment bundle does not bind all frozen model/data identities")
    return deployment


def _load_harness():
    if not HARNESS_PATH.is_file() or sha256_file(HARNESS_PATH) != HARNESS_SHA256:
        raise Task118Error("Task86 paired-eval harness identity mismatch")
    recovery = HARNESS_PATH.parent / "recovery03"
    if not recovery.is_dir():
        raise Task118Error("Task86 recovery03 preflight helper is missing")
    if str(recovery) not in sys.path:
        sys.path.insert(0, str(recovery))
    return load_module(HARNESS_PATH, "task118_frozen_task86_harness")


def _validate_candidate() -> dict[str, Any]:
    if not TASK117_RECEIPT_PATH.is_file() or sha256_file(TASK117_RECEIPT_PATH) != TASK117_RECEIPT_SHA256:
        raise Task118Error("Task117 merge receipt missing or SHA256 mismatch")
    receipt = json.loads(TASK117_RECEIPT_PATH.read_text(encoding="utf-8"))
    if receipt.get("schema") != "TASK117_POSTHOC_MERGE_CLAIM_V1" and receipt.get("schema") != "TASK117_POSTHOC_MERGE_RECEIPT_V1":
        raise Task118Error("Task117 receipt schema mismatch")
    if (receipt.get("status") != "POSTHOC_CPU_MERGE_COMPLETE"
            or receipt.get("model_name") != "M2_POSTHOC_CANDIDATE"
            or receipt.get("merged_model_root") != str(CANDIDATE_ROOT)
            or receipt.get("merged_tree_sha256") != CANDIDATE_TREE_SHA256
            or receipt.get("task115_status") != "FAILED / ONE_SHOT_CONSUMED"
            or receipt.get("task115_original_completion_receipt") != "ABSENT"
            or receipt.get("task116_verdict") != "ARTIFACT_CANDIDATE_VERIFIED"
            or receipt.get("task116_verdict_sha256") != TASK116_VERDICT_SHA256):
        raise Task118Error("Task117 post-hoc provenance contract mismatch")
    tree, rows, size = inventory(CANDIDATE_ROOT)
    if tree != CANDIDATE_TREE_SHA256 or rows != receipt.get("merged_files"):
        raise Task118Error("candidate model tree differs from Task117 receipt")
    config_path = CANDIDATE_ROOT / "config.json"
    config_sha = sha256_file(config_path)
    if config_sha != "434a5e1130330ca50d8f5bf89619f0931895b19039add18aa4f612bc6e596ca4":
        raise Task118Error("candidate config SHA256 differs from Task117 receipt")
    if len(rows) != 14 or size < 16_000_000_000:
        raise Task118Error(f"candidate file inventory/size unexpected: files={len(rows)}, bytes={size}")
    return {
        "role": "M2_POSTHOC_CANDIDATE",
        "path": str(CANDIDATE_ROOT),
        "tree_sha256": tree,
        "config_sha256": config_sha,
        "task117_receipt_sha256": TASK117_RECEIPT_SHA256,
        "task115_status": receipt["task115_status"],
        "task115_original_completion_receipt": receipt["task115_original_completion_receipt"],
        "task116_verdict": receipt["task116_verdict"],
        "task116_verdict_sha256": TASK116_VERDICT_SHA256,
        "files": len(rows),
        "bytes": size,
    }


def _load_historical_trajectories(path: Path, expected_sha: str, expected_keys: list[tuple[str, int, int]]) -> dict[tuple[str, int, int], int]:
    if not path.is_file() or sha256_file(path) != expected_sha:
        raise Task118Error(f"historical trajectory file missing or changed: {path}")
    rows = []
    for line in path.read_text(encoding="utf-8").splitlines():
        if not line.strip():
            continue
        obj = json.loads(line)
        if "eval_seed" in obj:
            key = (str(obj.get("task_id", "")), int(obj["eval_seed"]), int(obj.get("eval_slot", -1)))
            reward_raw = obj.get("reward", -1)
            if type(reward_raw) is not int or reward_raw not in (0, 1):
                raise Task118Error(f"historical verifier reward is not binary: {path} {key}")
            reward = reward_raw
            rows.append((key, reward))
    observed_keys = [key for key, _ in rows]
    if observed_keys != expected_keys or len(set(observed_keys)) != 40:
        raise Task118Error(f"historical trajectory key/order mismatch: {path}")
    return dict(rows)


def _runtime_source_identities(m0_started_unix: float) -> dict[str, Any]:
    identities = {}
    for module_name in (
        "n20_termigen_adapter",
        "terminal_rlsd.termigen_env",
        "terminal_rlsd.termigen_skyrl_env",
        "formal_v22_stage0a_action_format",
    ):
        module = sys.modules.get(module_name)
        if module is None or not getattr(module, "__file__", None):
            raise Task118Error(f"historical evaluator source module was not imported: {module_name}")
        path = Path(module.__file__).resolve()
        if not path.is_file():
            raise Task118Error(f"runtime source module path is not a file: {module_name}: {path}")
        stat = path.stat()
        if stat.st_mtime > m0_started_unix or stat.st_ctime > m0_started_unix:
            raise Task118Error(f"runtime source changed after historical M0 execution: {module_name}")
        identities[module_name] = {
            "path": str(path),
            "sha256": sha256_file(path),
            "size_bytes": stat.st_size,
            "mtime_unix": stat.st_mtime,
            "ctime_unix": stat.st_ctime,
            "mtime_predates_m0": True,
            "ctime_predates_m0": True,
        }
    return identities


def historical_task86_harness_sha(runtime: dict[str, Any]) -> Any:
    return runtime.get("task86_harness_sha256", runtime.get("task86_paired_harness_sha256"))


def _validate_historical_m3_harness_records(
    started: dict[str, Any], frozen_manifest: dict[str, Any], preflight: dict[str, Any],
    claim: dict[str, Any], preflight_file_sha256: str,
) -> dict[str, Any]:
    runtime_evidence = started.get("evaluation_runtime", {})
    embedded_harness_sha = historical_task86_harness_sha(runtime_evidence)
    expected_model = {
        "path": str(M3_ROOT),
        "tree_sha256": M3_TREE_SHA256,
        "config_sha256": M3_CONFIG_SHA256,
    }
    checks = (
        embedded_harness_sha in (None, HARNESS_SHA256),
        preflight.get("status") == "TASK86_M3_EVAL_PREFLIGHT_PASS_NO_MODEL_CALL",
        preflight.get("condition") == "TASK86_M3_M2_AFTER_FIVE_GRPO_UPDATES",
        preflight.get("evaluation_manifest_sha256") == FROZEN_MANIFEST_SHA256,
        preflight.get("evaluator_harness_sha256") == HARNESS_SHA256,
        preflight.get("evaluator_script_sha256") == HARNESS_SHA256,
        preflight.get("n20_eval_core_sha256") == N20_CORE_SHA256,
        preflight.get("m3_adapter_sha256") == "3bf806123707dfa024b0fca030186ddcec835bf5b1d0f0437ee0ebeb2048125a",
        preflight.get("model", {}).get("path") == expected_model["path"],
        preflight.get("model", {}).get("tree_sha256") == expected_model["tree_sha256"],
        preflight.get("model", {}).get("config_sha256") == expected_model["config_sha256"],
        preflight.get("evaluation_settings_sha256") == canonical_sha(frozen_manifest["evaluation"]),
        claim.get("status") == "TASK86_M3_EVAL_CLAIM_CONSUMED",
        claim.get("condition") == preflight.get("condition"),
        claim.get("evaluation_manifest_sha256") == FROZEN_MANIFEST_SHA256,
        claim.get("evaluator_harness_sha256") == HARNESS_SHA256,
        claim.get("evaluator_core_sha256") == N20_CORE_SHA256,
        claim.get("m3_adapter_sha256") == preflight.get("m3_adapter_sha256"),
        claim.get("model", {}).get("path") == expected_model["path"],
        claim.get("model", {}).get("tree_sha256") == expected_model["tree_sha256"],
        claim.get("model", {}).get("config_sha256") == expected_model["config_sha256"],
        claim.get("preflight_sha256") == preflight_file_sha256,
        runtime_evidence.get("claim_sha256") == M3_CLAIM_SHA256,
        runtime_evidence.get("task86_frozen_manifest_sha256") == FROZEN_MANIFEST_SHA256,
        runtime_evidence.get("pinned_n20_evaluator_core_sha256") == N20_CORE_SHA256,
    )
    if not all(checks):
        raise Task118Error("historical M3 Task86 manifest/evaluator/model binding did not pass")
    return {
        "preflight_sha256": M3_PREFLIGHT_SHA256,
        "claim_sha256": M3_CLAIM_SHA256,
        "evaluator_harness_sha256": HARNESS_SHA256,
        "evaluator_core_sha256": N20_CORE_SHA256,
        "manifest_sha256": FROZEN_MANIFEST_SHA256,
        "model_tree_sha256": M3_TREE_SHA256,
        "binding_source": "M3_PREFLIGHT and consumed EVAL_CLAIM; RUN_STARTED omitted the harness field",
    }


def _verify_historical_m3_harness_binding(started: dict[str, Any], frozen_manifest: dict[str, Any]) -> dict[str, Any]:
    status_root = TASK86_ROOT / "status/task86_m3_eval_v2"
    preflight_path = status_root / "M3_PREFLIGHT.json"
    claim_path = status_root / "M3_EVAL_CLAIM.json"
    if (not preflight_path.is_file() or sha256_file(preflight_path) != M3_PREFLIGHT_SHA256
            or not claim_path.is_file() or sha256_file(claim_path) != M3_CLAIM_SHA256):
        raise Task118Error("historical M3 evaluator/harness preflight or claim identity mismatch")
    preflight = json.loads(preflight_path.read_text(encoding="utf-8"))
    claim = json.loads(claim_path.read_text(encoding="utf-8"))
    return _validate_historical_m3_harness_records(
        started, frozen_manifest, preflight, claim, M3_PREFLIGHT_SHA256,
    )


def _historical_baselines(harness, frozen_manifest: dict[str, Any]) -> dict[str, Any]:
    expected_keys = [
        (str(row["task_id"]), int(row["seed"]), int(row["slot"]))
        for row in frozen_manifest["entries"]
    ]
    if len(expected_keys) != 40 or len(set(expected_keys)) != 40:
        raise Task118Error("frozen DEV40 manifest does not contain 40 unique ordered slots")
    expected_tasks = list(frozen_manifest["heldout_eval_task_ids"])
    if len(expected_tasks) != 10 or len(set(expected_tasks)) != 10:
        raise Task118Error("frozen DEV10 task identities are not ten unique tasks")
    task97 = json.loads(TASK97_MANIFEST_PATH.read_text(encoding="utf-8"))
    if sha256_file(TASK97_MANIFEST_PATH) != TASK97_MANIFEST_SHA256:
        raise Task118Error("Task97 TRAIN10 data manifest SHA256 mismatch")
    train_ids = list(task97.get("task86_train_task_ids_in_frozen_order", []))
    if len(train_ids) != 10 or len(set(train_ids)) != 10 or set(train_ids) & set(expected_tasks):
        raise Task118Error("Task97 TRAIN10 and frozen DEV10 are not proven disjoint")
    split, old_eval, _, old_entries = harness._load_rows_and_manifests()
    if list(split.get("heldout_eval_task_ids", [])) != expected_tasks:
        raise Task118Error("Task86 split heldout tasks differ from frozen DEV manifest")
    harness.validate_task86_schedule(expected_tasks, split["eval_rollout_manifest"])
    if len(old_eval.get("entries", [])) != 40:
        raise Task118Error("source N20 evaluation manifest does not contain 40 entries")
    sif_ids = {}
    for task in expected_tasks:
        candidates = old_entries.get(task, [])
        if len(candidates) != 2:
            raise Task118Error(f"historical environment identity count is not two per DEV task: {task}")
        for entry in candidates:
            sif = Path(entry["sif_path"])
            if not sif.is_file() or sif.stat().st_size != int(entry["sif_bytes"]) or sha256_file(sif) != entry["sif_sha256"]:
                raise Task118Error(f"frozen Task86 SIF missing or changed: {task}")
            sif_ids[task] = entry["sif_sha256"]

    m0_tree, m0_files, m0_bytes = inventory(M0_ROOT)
    if m0_tree != M0_TREE_SHA256 or sha256_file(M0_ROOT / "config.json") != M0_CONFIG_SHA256:
        raise Task118Error("live frozen M0 model tree/config differs from Task86 comparator identity")

    comparisons = {}
    roots = {
        "M0": TASK86_ROOT / "runs/task86_m0_m2_eval_v1/M0",
        "M2": TASK86_ROOT / "runs/task86_m0_m2_eval_v1/M2",
        "M3": TASK86_ROOT / "runs/task86_m3_eval_v2/M3",
    }
    started_sha_expected = {
        "M0": M0_RUN_STARTED_SHA256,
        "M2": "d9c8c2e0043a022d0fdd8a0291804bbd2ff51bee126ba6a96a8f3f85f95d468b",
        "M3": "6ce72a126d8932a4564cdfc035e179da612ee5d19ed24ef3d68c15e3ba01d1ff",
    }
    for name, (status, expected_successes, summary_sha, trajectories_sha) in HISTORICAL_EXPECTATIONS.items():
        root = roots[name]
        summary_path, trajectory_path, started_path = root / "summary.json", root / "trajectories.jsonl", root / "RUN_STARTED.json"
        if not started_path.is_file() or sha256_file(started_path) != started_sha_expected[name]:
            raise Task118Error(f"historical {name} run-start identity mismatch")
        if not summary_path.is_file() or sha256_file(summary_path) != summary_sha:
            raise Task118Error(f"historical {name} summary differs from accepted closeout")
        summary = json.loads(summary_path.read_text(encoding="utf-8"))
        if summary.get("status") != status or summary.get("completed_trajectories") != 40 or summary.get("success_count") != expected_successes:
            raise Task118Error(f"historical {name} summary does not match accepted 40-slot result")
        trajectories = _load_historical_trajectories(trajectory_path, trajectories_sha, expected_keys)
        started = json.loads(started_path.read_text(encoding="utf-8"))
        runtime = started.get("evaluation_runtime", {})
        m3_harness_binding = None
        if name == "M3" and historical_task86_harness_sha(runtime) is None:
            m3_harness_binding = _verify_historical_m3_harness_binding(started, frozen_manifest)
            harness_bound = m3_harness_binding["evaluator_harness_sha256"]
        else:
            harness_bound = historical_task86_harness_sha(runtime)
        if (started.get("evaluation_manifest_sha256") != FROZEN_MANIFEST_SHA256
                or started.get("evaluator_script_sha256") != N20_CORE_SHA256
                or runtime.get("pinned_n20_evaluator_core_sha256") != N20_CORE_SHA256
                or harness_bound != HARNESS_SHA256
                or runtime.get("task86_manifest_sha256", runtime.get("task86_frozen_manifest_sha256")) != FROZEN_MANIFEST_SHA256):
            raise Task118Error(f"historical {name} evaluator/manifest binding mismatch")
        model_path, model_tree, model_config = MODEL_EXPECTATIONS[name]
        if (started.get("model_path") != str(model_path)
                or started.get("checkpoint_tree_sha256") != model_tree
                or started.get("model_config_sha256") != model_config):
            raise Task118Error(f"historical {name} model identity mismatch")
        expected_override = {"architectures": ["Qwen3ForCausalLM"]} if name == "M3" else {}
        if (started.get("inference_dtype") != "bfloat16"
                or int(started.get("max_turns", -1)) != MAX_TURNS
                or int(started.get("evaluation_optimizer_updates", -1)) != 0
                or started.get("vllm_hf_overrides", {}) != expected_override):
            raise Task118Error(f"historical {name} runtime/decode wrapper settings mismatch")
        if name == "M0":
            if (started.get("checkpoint_tree_sha256") != M0_TREE_SHA256
                    or started.get("model_config_sha256") != M0_CONFIG_SHA256
                    or started.get("condition") != "TASK86_M0_TASK83_MERGED_SFT_ZERO_UPDATE"):
                raise Task118Error("historical M0 model identity/condition mismatch")
            rt = runtime.get("runtime", {})
            if (rt.get("python_executable") != "/mnt/data/ywj/rlsd_terminal_runtime08/venv/bin/python"
                    or rt.get("python_version") != "3.12.14"
                    or rt.get("skyrl_commit") != "fc591709e31e215c0147db748cb03208bb1c9e8b"
                    or rt.get("skyrl_worktree_clean") is not True):
                raise Task118Error("historical M0 fixed runtime/SkyRL identity mismatch")
        comparisons[name] = {
            "status": status,
            "successes": expected_successes,
            "trajectories": trajectories,
            "summary_sha256": summary_sha,
            "trajectories_sha256": trajectories_sha,
            "run_started_sha256": started_sha_expected[name],
            "harness_binding": m3_harness_binding or {
                "evaluator_harness_sha256": harness_bound,
                "binding_source": "RUN_STARTED evaluation_runtime",
            },
            "run_started": started,
        }
    # Prove the shared inference packages predate the historical M0 start.
    m0_started = float(comparisons["M0"]["run_started"].get("started_unix", 0))
    if m0_started <= 0:
        raise Task118Error("historical M0 started_unix is missing or invalid")
    runtime_sources = _runtime_source_identities(m0_started)
    package_versions = {}
    import torch, transformers, tokenizers, safetensors
    from vllm import __version__ as vllm_version
    for package, version in {
        "vllm": vllm_version,
        "transformers": transformers.__version__,
        "torch": torch.__version__,
        "tokenizers": tokenizers.__version__,
        "safetensors": safetensors.__version__,
    }.items():
        dist = importlib.metadata.distribution(package)
        files = [Path(dist.locate_file(item)) for item in (dist.files or [])]
        existing_times = [p.stat().st_mtime for p in files if p.exists()]
        existing_ctimes = [p.stat().st_ctime for p in files if p.exists()]
        latest = max(existing_times, default=0.0)
        latest_ctime = max(existing_ctimes, default=0.0)
        record_path = Path(dist._path) / "RECORD"
        record_sha = sha256_file(record_path) if record_path.is_file() else None
        if latest > m0_started or latest_ctime > m0_started:
            raise Task118Error(f"runtime package {package} has files changed after historical M0 execution")
        package_versions[package] = {
            "version": version,
            "module_path": str(Path(__import__(package).__file__).resolve()),
            "distribution_path": str(Path(dist._path).resolve()),
            "distribution_record_sha256_current": record_sha,
            "distribution_latest_file_mtime_unix": latest,
            "distribution_latest_file_ctime_unix": latest_ctime,
            "predates_m0_by_mtime_and_ctime": True,
        }
    if package_versions["vllm"]["version"] != "0.9.2" or package_versions["transformers"]["version"] != "4.53.0":
        raise Task118Error("current fixed inference package versions differ from the established Task86 runtime")
    return {
        "ordered_slot_keys_sha256": canonical_sha(expected_keys),
        "ordered_slot_keys": [list(key) for key in expected_keys],
        "heldout_task_ids": expected_tasks,
        "train_task_ids": train_ids,
        "train_dev_disjoint": True,
        "sif_sha256_by_task": sif_ids,
        "baselines": {
            name: {key: value for key, value in record.items() if key != "trajectories" and key != "run_started"}
            for name, record in comparisons.items()
        },
        "historical_m3_harness_binding": comparisons["M3"]["harness_binding"],
        "baseline_trajectory_maps": {name: record["trajectories"] for name, record in comparisons.items()},
        "runtime_packages": package_versions,
        "runtime_source_modules": runtime_sources,
        "m0_live_model_tree": {"path": str(M0_ROOT), "tree_sha256": m0_tree, "config_sha256": M0_CONFIG_SHA256, "files": len(m0_files), "bytes": m0_bytes},
        "vllm_version_historical_binding_note": "M0 RUN_STARTED did not separately serialize vLLM version or package-lock hash. The exact Python executable/prefix is bound; current vLLM is 0.9.2 and all installed distribution files including RECORD have filesystem ctime before M0 started_unix. This is strong timestamp-backed environment continuity, not a historical package-lock digest.",
    }


def _validate_cuda_visibility(*, cpu_only: bool, visible_devices: str | None, device_count: int,
                              cuda_available: bool, cuda_initialized: bool) -> None:
    if cpu_only:
        if visible_devices != "" or device_count != 0 or cuda_available or cuda_initialized:
            raise Task118Error("CPU-only preflight requires hidden, unavailable, uninitialized CUDA")
    elif device_count != len(EXPECTED_GPU_UUIDS) or not cuda_available:
        raise Task118Error("Task118 launch requires all eight authorized GPUs to be CUDA-visible")


def _candidate_config_and_tokenizer(harness, frozen_manifest: dict[str, Any], split: dict[str, Any], rows: dict[str, Any],
                                    *, cpu_only: bool) -> dict[str, Any]:
    from transformers import AutoConfig, AutoTokenizer
    from formal_v22_stage0a_action_format import ModeAwareTokenizer
    import torch
    from vllm import ModelRegistry, SamplingParams

    roots = {"M0": M0_ROOT, "M2": M2_ROOT, "M3": M3_ROOT, "candidate": CANDIDATE_ROOT}
    file_hashes = {name: {file: sha256_file(root / file) for file in TOKENIZER_FILES} for name, root in roots.items()}
    if not all(file_hashes["M0"] == file_hashes[name] for name in ("M2", "M3", "candidate")):
        raise Task118Error("candidate tokenizer files are not byte-identical to M0/M2/M3")

    raw_configs = {name: json.loads((root / "config.json").read_text(encoding="utf-8")) for name, root in roots.items()}
    if raw_configs["candidate"].get("architectures") != ["Qwen3ForCausalLM"]:
        raise Task118Error("candidate architecture metadata is not native Qwen3ForCausalLM")
    if raw_configs["candidate"].get("model_type") != "qwen3":
        raise Task118Error("candidate config model_type is not qwen3")
    differences = {
        key: {"M0": raw_configs["M0"].get(key), "candidate": raw_configs["candidate"].get(key)}
        for key in sorted(set(raw_configs["M0"]) | set(raw_configs["candidate"]))
        if raw_configs["M0"].get(key) != raw_configs["candidate"].get(key)
    }
    if set(differences) != {"layer_types", "transformers_version"}:
        raise Task118Error(f"unexpected M0/candidate raw config differences: {sorted(differences)}")
    config0 = AutoConfig.from_pretrained(str(M0_ROOT), local_files_only=True, trust_remote_code=False)
    configc = AutoConfig.from_pretrained(str(CANDIDATE_ROOT), local_files_only=True, trust_remote_code=False)
    semantic_fields = (
        "model_type", "vocab_size", "hidden_size", "intermediate_size", "num_hidden_layers",
        "num_attention_heads", "num_key_value_heads", "head_dim", "max_position_embeddings",
        "tie_word_embeddings", "rope_theta", "rms_norm_eps", "use_sliding_window",
    )
    semantic = {field: {"M0": getattr(config0, field, None), "candidate": getattr(configc, field, None)} for field in semantic_fields}
    if any(pair["M0"] != pair["candidate"] for pair in semantic.values()):
        raise Task118Error("effective M0/candidate Qwen3 architecture settings differ")
    layers0 = getattr(config0, "layer_types", None)
    layersc = getattr(configc, "layer_types", None)
    if layers0 is not None and layersc is not None and list(layers0) != list(layersc):
        raise Task118Error("effective Qwen3 layer_types differ between M0 and candidate")
    _, resolved_arch = ModelRegistry.inspect_model_cls(configc.architectures)
    if resolved_arch != "Qwen3ForCausalLM":
        raise Task118Error(f"candidate vLLM architecture resolves unexpectedly: {configc.architectures} -> {resolved_arch}")

    tokenizers = {}
    raw_tokenizers = {}
    for name, root in roots.items():
        tok = AutoTokenizer.from_pretrained(str(root), local_files_only=True, use_fast=True, trust_remote_code=False)
        tok.padding_side = "left"
        raw_tokenizers[name] = tok
        tokenizers[name] = ModeAwareTokenizer(tok, "current_thinking")
    prompt_lengths = {}
    for task_id in split["heldout_eval_task_ids"]:
        prompt = rows[task_id]["prompt"]
        ids = {name: tokenizer.apply_chat_template(prompt, add_generation_prompt=False, tokenize=True) for name, tokenizer in tokenizers.items()}
        if any(not sequence or len(sequence) > MAX_INPUT_TOKENS for sequence in ids.values()):
            raise Task118Error(f"tokenized Task86 prompt is empty or exceeds the frozen cap: {task_id}")
        if not all(ids["M0"] == ids[name] for name in ("M2", "M3", "candidate")):
            raise Task118Error(f"candidate prompt token IDs differ from historical models: {task_id}")
        prompt_lengths[task_id] = len(ids["M0"])

    SamplingParams(
        temperature=0.0, top_p=1.0, top_k=-1, min_p=0.0,
        max_tokens=MAX_GENERATE_TOKENS_PER_TURN,
        stop=["</command>", "</action>"], include_stop_str_in_output=True, seed=311,
    )
    cuda_initialized = torch.cuda.is_initialized()
    cuda_available = torch.cuda.is_available()
    visible_devices = os.environ.get("CUDA_VISIBLE_DEVICES")
    device_count = torch.cuda.device_count()
    _validate_cuda_visibility(
        cpu_only=cpu_only, visible_devices=visible_devices, device_count=device_count,
        cuda_available=cuda_available, cuda_initialized=cuda_initialized,
    )
    return {
        "tokenizer_file_sha256": file_hashes,
        "tokenizer_files_byte_identical": True,
        "tokenizer_vocab_size": len(raw_tokenizers["candidate"]),
        "prompt_token_ids_equal_to_m0_m2_m3_for_all_10_tasks": True,
        "prompt_lengths": prompt_lengths,
        "candidate_raw_config_differences_from_m0": differences,
        "effective_qwen3_config_fields": semantic,
        "effective_layer_types_equal": layers0 is None or layersc is None or list(layers0) == list(layersc),
        "vllm_architecture_resolution": {"model_architectures": configc.architectures, "resolved": resolved_arch, "hf_overrides": {}},
        "sampling_parameters": {
            "temperature": 0, "top_p": 1, "top_k": -1, "min_p": 0,
            "max_tokens_per_turn": MAX_GENERATE_TOKENS_PER_TURN,
            "stop": ["</command>", "</action>"], "include_stop_str_in_output": True,
        },
        "model_weights_loaded": False,
        "generation_requests": 0,
    }


def _runtime_versions(runtime: dict[str, Any]) -> dict[str, Any]:
    import torch, transformers, tokenizers, safetensors
    from vllm import __version__ as vllm_version
    versions = {
        "python": sys.version.split()[0], "python_executable": sys.executable,
        "torch": torch.__version__, "transformers": transformers.__version__,
        "vllm": vllm_version, "tokenizers": tokenizers.__version__, "safetensors": safetensors.__version__,
        "accelerate": importlib.metadata.version("accelerate"),
        "func_timeout": runtime.get("func_timeout_version"),
        "skyrl_commit": runtime.get("skyrl_commit"),
        "pythonpath": runtime.get("pythonpath"),
        "skyrl_worktree_clean": runtime.get("skyrl_worktree_clean"),
    }
    expected = {
        "python": "3.12.14", "torch": "2.7.0+cu128", "transformers": "4.53.0",
        "vllm": "0.9.2", "tokenizers": "0.21.2", "safetensors": "0.5.3",
        "accelerate": "1.8.1", "func_timeout": "4.3.5",
        "skyrl_commit": "fc591709e31e215c0147db748cb03208bb1c9e8b", "skyrl_worktree_clean": True,
    }
    if any(versions.get(key) != value for key, value in expected.items()):
        raise Task118Error(f"fixed Task86 runtime identity mismatch: {versions}")
    validate_fixed_python_executable(sys.executable, Path("/mnt/data/ywj/rlsd_terminal_runtime08/venv/bin/python"))
    return versions


def _check_output_paths() -> None:
    ensure_absent((RUN_ROOT, CLAIM_PATH, RESOURCE_LAUNCH_PATH, FAILURE_PATH, COMPLETION_PATH))
    if RUNS_ROOT.exists() or RUNS_ROOT.is_symlink():
        raise Task118Error("Task118 runs root already exists; refusing a reused output tree")
    if STATUS_ROOT.is_symlink() or RUNS_ROOT.is_symlink() or RUN_ROOT.parent.is_symlink():
        raise Task118Error("Task118 output roots may not be symlinks")
    if not TASK118_ROOT.is_dir() or not os.access(TASK118_ROOT, os.W_OK | os.X_OK):
        raise Task118Error("Task118 root missing or not writable")


def _check_task118_process_conflicts() -> None:
    result = subprocess.run(["ps", "-eo", "pid=,comm=,args="], check=True, capture_output=True, text=True, timeout=10)
    conflicts = []
    for line in result.stdout.splitlines():
        fields = line.strip().split(None, 2)
        if len(fields) < 3:
            continue
        try:
            pid = int(fields[0])
        except ValueError:
            continue
        comm, args = fields[1], fields[2]
        if pid == os.getpid() or not ("python" in comm.casefold() or "torchrun" in comm.casefold()):
            continue
        if any(token in args for token in ("task118_posthoc_eval.py", "task86_m3_eval.py")):
            conflicts.append(line.strip())
    if conflicts:
        raise Task118Error(f"active Task118/competing Task86 evaluation process detected: {conflicts}")


def _collect(*, include_baselines: bool = True, cpu_only: bool = True) -> tuple[Any, Any, dict[str, Any], dict[str, Any], dict[str, Any], dict[str, Any]]:
    if cpu_only and os.environ.get("CUDA_VISIBLE_DEVICES") != "":
        raise Task118Error("model-free preflight requires CUDA_VISIBLE_DEVICES to be exactly empty")
    deployment = _load_deployment()
    harness = _load_harness()
    core, runtime, old_report, rebuilt_manifest = harness._prepare_runtime_and_probe(run_probe=False)
    if sha256_file(core.__file__) != N20_CORE_SHA256:
        raise Task118Error("frozen Task86 N20 evaluator core SHA mismatch")
    if sha256_file(FROZEN_MANIFEST_PATH) != FROZEN_MANIFEST_SHA256:
        raise Task118Error("frozen Task86 DEV40 manifest SHA mismatch")
    frozen_manifest = json.loads(FROZEN_MANIFEST_PATH.read_text(encoding="utf-8"))
    if rebuilt_manifest != frozen_manifest:
        raise Task118Error("reconstructed Task86 manifest differs from frozen bytes")
    split, _, rows, _ = harness._load_rows_and_manifests()
    candidate = _validate_candidate()
    if candidate["tree_sha256"] != deployment.get("candidate_tree_sha256"):
        raise Task118Error("deployment bundle candidate tree identity mismatch")
    if TASK117_RECEIPT_SHA256 != deployment.get("task117_receipt_sha256"):
        raise Task118Error("deployment bundle Task117 receipt identity mismatch")
    settings = _candidate_config_and_tokenizer(harness, frozen_manifest, split, rows, cpu_only=cpu_only)
    versions = _runtime_versions(runtime)
    baselines = _historical_baselines(harness, frozen_manifest) if include_baselines else None
    _check_task118_process_conflicts()
    return harness, core, runtime, candidate, settings, {
        "deployment": deployment,
        "versions": versions,
        "manifest": frozen_manifest,
        "split": split,
        "rows": rows,
        "baselines": baselines,
        "old_report": old_report,
    }


def _resource_snapshot(harness) -> dict[str, Any]:
    resources = harness._resource_snapshot()
    if tuple(row["uuid"] for row in resources["gpus"]) != EXPECTED_GPU_UUIDS:
        raise Task118Error("live GPU UUID order/set differs from Task86 authorized eight-GPU set")
    if resources.get("compute_pids"):
        raise Task118Error("a GPU compute process is active; exclusive evaluation gate fails")
    if any(int(row["memory_used_mib"]) != 0 for row in resources["gpus"]):
        raise Task118Error("one or more authorized GPUs have nonzero memory use")
    if int(resources["disk_free_bytes"]) < DISK_RESERVATION_BYTES + DISK_GUARD_BYTES:
        raise Task118Error("Task118 disk reserve plus guard not satisfied")
    if int(resources["ram_available_bytes"]) < RAM_MIN_BYTES:
        raise Task118Error("Task118 host RAM reserve not satisfied")
    resources["authorization_source"] = "Prior explicit user authorization for the eight-GPU server, accepted by Supervisor; no administrator approval is claimed."
    return resources


def _core_preflight(candidate: dict[str, Any], runtime: dict[str, Any], manifest: dict[str, Any], current_free_bytes: int) -> dict[str, Any]:
    return {
        "status": "TASK86_EVAL_PREFLIGHT_PASS",
        "condition": CONDITION,
        "scope": SCOPE,
        "evaluation_manifest_sha256": FROZEN_MANIFEST_SHA256,
        "source_parquet_sha256": "bc060010aeefc86fb64609bcfaf927e63bffa7558fb3ce7dd6f6c5fb908161ff",
        "n20_eval_core_sha256": N20_CORE_SHA256,
        "harness_sha256": HARNESS_SHA256,
        "task118_adapter_sha256": sha256_file(Path(__file__).resolve()),
        "task117_receipt_sha256": TASK117_RECEIPT_SHA256,
        "model": {"path": candidate["path"], "tree_sha256": candidate["tree_sha256"], "config_sha256": candidate["config_sha256"]},
        "runtime": runtime,
        "decode_and_environment_settings_sha256": canonical_sha(manifest["evaluation"]),
        "trajectory_count": MAX_TRAJECTORIES,
        "maximum_model_calls": MAX_GENERATION_REQUESTS,
        "optimizer_updates": 0,
        "critic_calls": 0,
        "teacher_forwards": 0,
        "free_bytes": current_free_bytes,
        "evaluator_script_sha256": N20_CORE_SHA256,
    }


def _preflight_static_payload(deployment: dict[str, Any], candidate: dict[str, Any], settings: dict[str, Any],
                              versions: dict[str, Any], baselines: dict[str, Any]) -> dict[str, Any]:
    return {
        "source_commit": deployment["source_commit"],
        "branch": deployment["branch"],
        "runner_sha256": sha256_file(Path(__file__).resolve()),
        "task117_candidate": candidate,
        "task86_manifest_sha256": FROZEN_MANIFEST_SHA256,
        "slot_count": 40,
        "slot_order_sha256": baselines["ordered_slot_keys_sha256"],
        "train_dev_disjoint": baselines["train_dev_disjoint"],
        "historical_m0_comparator": "PASS_MODEL_EVALUATOR_MANIFEST_TOKENIZER_VERIFIER_SIF_AND_RUNTIME_CONTINUITY; HISTORICAL_VLLM_LOCK_HASH_ABSENT",
        "historical_runtime_packages": baselines["runtime_packages"],
        "historical_runtime_source_modules": baselines["runtime_source_modules"],
        "historical_m0_live_model_tree": baselines["m0_live_model_tree"],
        "historical_m3_harness_binding": baselines["historical_m3_harness_binding"],
        "historical_runtime_limit": baselines["vllm_version_historical_binding_note"],
        "candidate_model_free_checks": settings,
        "runtime": versions,
        "evaluator_core_sha256": N20_CORE_SHA256,
        "evaluator_harness_sha256": HARNESS_SHA256,
        "evaluation_settings_sha256": canonical_sha(json.loads(FROZEN_MANIFEST_PATH.read_text(encoding="utf-8"))["evaluation"]),
        "model_loads": 0,
        "generation_requests": 0,
        "training_updates": 0,
    }


def mode_preflight() -> None:
    _check_output_paths()
    ensure_absent((PREFLIGHT_PATH, CORE_PREFLIGHT_PATH, RESOURCE_PREFLIGHT_PATH))
    harness, core, runtime, candidate, settings, extra = _collect(cpu_only=True)
    _validate_historical_summaries_and_maps(extra)
    resources = _resource_snapshot(harness)
    static_payload = _preflight_static_payload(extra["deployment"], candidate, settings, extra["versions"], extra["baselines"])
    preflight = {
        "schema": "TASK118_MODEL_FREE_PREFLIGHT_V1",
        "status": "PRECLAIM_PASS_NO_MODEL_LOAD_NO_GENERATION",
        "created_unix": time.time(),
        **static_payload,
        "resource_snapshot_sha256": canonical_sha(resources),
        "resource_snapshot": resources,
    }
    core_preflight = _core_preflight(candidate, runtime, extra["manifest"], int(resources["disk_free_bytes"]))
    preflight["core_preflight_sha256"] = canonical_sha(core_preflight)
    preflight_sha = write_exclusive_json(PREFLIGHT_PATH, preflight)
    core_preflight_sha = write_exclusive_json(CORE_PREFLIGHT_PATH, core_preflight)
    resource_sha = write_exclusive_json(RESOURCE_PREFLIGHT_PATH, resources)
    print(json.dumps({
        "status": preflight["status"], "preflight_sha256": preflight_sha,
        "core_preflight_sha256": core_preflight_sha,
        "resource_sha256": resource_sha, "candidate_tree_sha256": candidate["tree_sha256"],
        "manifest_sha256": FROZEN_MANIFEST_SHA256, "slots": 40,
        "gpus": len(resources["gpus"]), "disk_free_bytes": resources["disk_free_bytes"],
        "ram_available_bytes": resources["ram_available_bytes"],
        "model_loads": 0, "generation_requests": 0,
    }, sort_keys=True, indent=2), flush=True)


def _static_preflight(record: dict[str, Any]) -> dict[str, Any]:
    excluded = {"schema", "status", "created_unix", "resource_snapshot_sha256", "resource_snapshot", "core_preflight_sha256"}
    return {key: value for key, value in record.items() if key not in excluded}


def _validate_historical_summaries_and_maps(extra: dict[str, Any]) -> None:
    baselines = extra["baselines"]["baseline_trajectory_maps"]
    for name, expected in HISTORICAL_EXPECTATIONS.items():
        if sum(baselines[name].values()) != expected[1]:
            raise Task118Error(f"historical {name} trajectory map disagrees with the accepted success count")
    expected_m0_m2 = {"both_success": 9, "m0_only": 11, "m2_only": 0, "both_fail": 20}
    expected_m0_m3 = {"both_success": 16, "m0_only": 4, "m3_only": 8, "both_fail": 12}
    if pair_counts(baselines["M0"], baselines["M2"]) != expected_m0_m2:
        raise Task118Error("M0/M2 paired transitions differ from accepted Task86 closeout")
    if pair_counts(baselines["M0"], baselines["M3"], "M0", "M3") != expected_m0_m3:
        raise Task118Error("M0/M3 paired transitions differ from accepted Task86 closeout")


def pair_counts(left: dict[tuple[str, int, int], int], right: dict[tuple[str, int, int], int],
                left_name: str = "m0", right_name: str = "m2") -> dict[str, int]:
    if set(left) != set(right):
        raise Task118Error("paired trajectory maps do not have identical slot keys")
    return {
        "both_success": sum(left[key] == right[key] == 1 for key in left),
        f"{left_name.lower()}_only": sum(left[key] == 1 and right[key] == 0 for key in left),
        f"{right_name.lower()}_only": sum(left[key] == 0 and right[key] == 1 for key in left),
        "both_fail": sum(left[key] == right[key] == 0 for key in left),
    }


def validate_completed_summary(summary: dict[str, Any], trajectory_rewards: dict[tuple[str, int, int], int]) -> int:
    if summary.get("status") != SUMMARY_STATUS or summary.get("completed_trajectories") != 40:
        raise Task118Error("Task118 result did not complete the frozen 40-slot evaluation")
    if len(trajectory_rewards) != 40 or set(trajectory_rewards.values()) - {0, 1}:
        raise Task118Error("Task118 trajectories do not contain exactly 40 binary Verifier rewards")
    for key in ("model_calls", "success_count"):
        if type(summary.get(key)) is not int:
            raise Task118Error(f"Task118 summary field {key} must be an integer")
    try:
        success_rate = float(summary["success_rate"])
    except (KeyError, TypeError, ValueError, OverflowError) as exc:
        raise Task118Error("Task118 summary success_rate is missing or invalid") from exc
    if summary["model_calls"] < 0 or summary["model_calls"] > MAX_GENERATION_REQUESTS:
        raise Task118Error("Task118 generation request count exceeds the frozen 320-request budget")
    successes = sum(trajectory_rewards.values())
    if (summary["success_count"] != successes or not math.isfinite(success_rate)
            or abs(success_rate - successes / 40) > 1e-12):
        raise Task118Error("Task118 summary success totals disagree with the 40 trajectory Verifier rewards")
    return summary["model_calls"]


def build_transition_rows(maps: dict[str, dict[tuple[str, int, int], int]], candidate_name: str,
                         comparator_names: tuple[str, ...] = ("M0", "M2", "M3")) -> list[dict[str, Any]]:
    candidate = maps[candidate_name]
    result = []
    for name in comparator_names:
        counts = pair_counts(maps[name], candidate, name, candidate_name)
        result.append({
            "candidate": candidate_name,
            "comparator": name,
            "both_success": counts["both_success"],
            "comparator_only": counts[f"{name.lower()}_only"],
            "candidate_only": counts[f"{candidate_name.lower()}_only"],
            "both_fail": counts["both_fail"],
        })
    return result


def _set_core_globals(core, candidate: dict[str, Any], runtime: dict[str, Any], extra: dict[str, Any], claim_sha: str) -> dict[str, Any]:
    manifest = extra["manifest"]
    split = extra["split"]
    rows = extra["rows"]
    preflight = json.loads(PREFLIGHT_PATH.read_text(encoding="utf-8"))
    resources = json.loads(RESOURCE_LAUNCH_PATH.read_text(encoding="utf-8"))
    current_core_preflight = _core_preflight(candidate, runtime, manifest, int(resources["disk_free_bytes"]))
    core.MODEL = CANDIDATE_ROOT
    core.RUN_DIR = RUN_ROOT
    core.PREFLIGHT_PATH = CORE_PREFLIGHT_PATH
    core.CONDITION = CONDITION
    core.SUMMARY_STATUS = SUMMARY_STATUS
    core.EVALUATION_SCOPE = "TASK86_FIXED_DEV40_REPEATEDLY_OBSERVED_IN_POOL_NOT_EXTERNAL_GENERALIZATION"
    core.PARENT_TRAINING_UPDATES = 0
    core.CHECKPOINT_TREE_SHA256 = CANDIDATE_TREE_SHA256
    core.PARENT_TRAINING_EVIDENCE = {
        "source": "Task117 POSTHOC_CPU_MERGE_COMPLETE; Task116 ARTIFACT_CANDIDATE_VERIFIED",
        "task115_status": "FAILED / ONE_SHOT_CONSUMED",
        "task115_original_completion_receipt": "ABSENT",
        "task116_verdict_sha256": candidate["task116_verdict_sha256"],
        "task117_merge_receipt_sha256": TASK117_RECEIPT_SHA256,
        "task117_tree_sha256": CANDIDATE_TREE_SHA256,
        "evaluation_optimizer_updates": 0,
        "grpo_updates": 0,
    }
    core.EXPECTED_MANIFEST_SHA256 = FROZEN_MANIFEST_SHA256
    core.EXPECTED_PARQUET_SHA256 = "bc060010aeefc86fb64609bcfaf927e63bffa7558fb3ce7dd6f6c5fb908161ff"
    core.EXPECTED_MODEL_CONFIG_SHA256 = candidate["config_sha256"]
    core.DISK_GUARD_BYTES = DISK_GUARD_BYTES
    core.VLLM_HF_OVERRIDES = {}
    core.EVALUATION_RUNTIME_EVIDENCE = {
        "task118_adapter_sha256": sha256_file(Path(__file__).resolve()),
        "task118_source_commit": extra["deployment"]["source_commit"],
        "task117_receipt_sha256": TASK117_RECEIPT_SHA256,
        "task86_frozen_manifest_sha256": FROZEN_MANIFEST_SHA256,
        "task86_paired_harness_sha256": HARNESS_SHA256,
        "pinned_n20_evaluator_core_sha256": N20_CORE_SHA256,
        "runtime": runtime,
        "resource_snapshot_before_claim_sha256": canonical_sha(resources),
        "claim_sha256": claim_sha,
        "historical_m0_summary_sha256": M0_SUMMARY_SHA256,
        "historical_m0_trajectories_sha256": M0_TRAJECTORIES_SHA256,
        "historical_runtime_limit": preflight["historical_runtime_limit"],
    }
    core.MAX_INPUT_TOKENS = MAX_INPUT_TOKENS
    core.MAX_GENERATE_TOKENS_PER_TURN = MAX_GENERATE_TOKENS_PER_TURN
    core.MAX_TURNS = MAX_TURNS
    core.MAX_OUTPUT_CHARS = MAX_OUTPUT_CHARS
    core.MODEL_CALL_CEILING = MAX_GENERATION_REQUESTS
    # Preserve the frozen Task86 structural ceiling explicitly; no sampling or
    # scoring semantics are changed.
    entries = manifest["entries"]
    heldout_rows = {task: rows[task] for task in split["heldout_eval_task_ids"]}
    if len(entries) != MAX_TRAJECTORIES or len(heldout_rows) != 10:
        raise Task118Error("frozen DEV40 entries or Task86 task rows changed")
    return current_core_preflight


def mode_launch() -> None:
    _check_output_paths()
    if not PREFLIGHT_PATH.is_file() or not CORE_PREFLIGHT_PATH.is_file() or not RESOURCE_PREFLIGHT_PATH.is_file():
        raise Task118Error("fresh Task118 model-free preflight/resource evidence is required")
    recorded_preflight = json.loads(PREFLIGHT_PATH.read_text(encoding="utf-8"))
    if recorded_preflight.get("status") != "PRECLAIM_PASS_NO_MODEL_LOAD_NO_GENERATION":
        raise Task118Error("Task118 preflight did not pass")
    if time.time() - float(recorded_preflight.get("created_unix", 0)) > 1800:
        raise Task118Error("Task118 preflight is older than 30 minutes; no claim created")

    harness, core, runtime, candidate, settings, extra = _collect(cpu_only=False)
    _validate_historical_summaries_and_maps(extra)
    fresh_resources = _resource_snapshot(harness)
    preflight_static = _static_preflight(recorded_preflight)
    fresh_probe = _preflight_static_payload(extra["deployment"], candidate, settings, extra["versions"], extra["baselines"])
    if preflight_static != fresh_probe:
        raise Task118Error("fresh candidate/model/tokenizer/runtime identity differs from sealed preflight")
    if canonical_sha(json.loads(RESOURCE_PREFLIGHT_PATH.read_text(encoding="utf-8"))) != recorded_preflight.get("resource_snapshot_sha256"):
        raise Task118Error("persisted Task118 resource preflight SHA mismatch")
    if fresh_resources["disk_free_bytes"] < DISK_RESERVATION_BYTES + DISK_GUARD_BYTES:
        raise Task118Error("fresh disk reserve/guard failed immediately before claim")

    core_preflight = _core_preflight(candidate, runtime, extra["manifest"], int(fresh_resources["disk_free_bytes"]))
    saved_core = json.loads(CORE_PREFLIGHT_PATH.read_text(encoding="utf-8"))
    if canonical_sha(saved_core) != recorded_preflight.get("core_preflight_sha256"):
        raise Task118Error("stored Task86-core preflight binding is invalid")
    # Core performs an equality check between the saved and current static preflight.
    # Only free_bytes may change; evaluator_script_sha256 is an existing ignored field.
    core_preflight["free_bytes"] = int(fresh_resources["disk_free_bytes"])
    core_preflight["evaluator_script_sha256"] = N20_CORE_SHA256
    core_static = {k: v for k, v in core_preflight.items() if k not in {"free_bytes", "evaluator_script_sha256"}}
    saved_static = {k: v for k, v in saved_core.items() if k not in {"free_bytes", "evaluator_script_sha256"}}
    if core_static != saved_static:
        raise Task118Error("Task86-core preflight static identity changed")

    resource_file_sha = write_exclusive_json(RESOURCE_LAUNCH_PATH, fresh_resources)
    claim = {
        "schema": "TASK118_DEV40_EVAL_CLAIM_V1",
        "status": "TASK118_EVAL_CLAIM_CONSUMED",
        "authorization": "Supervisor Task118 conditional one-shot authorization supplied by user; only candidate DEV40 inference and Verifier scoring.",
        "source_commit": extra["deployment"]["source_commit"],
        "source_branch": extra["deployment"]["branch"],
        "runner_sha256": sha256_file(Path(__file__).resolve()),
        "deployment_sha256": sha256_file(DEPLOYMENT_PATH),
        "task117_receipt_sha256": TASK117_RECEIPT_SHA256,
        "candidate_model": candidate,
        "m0_tree_sha256": M0_TREE_SHA256,
        "task86_manifest_sha256": FROZEN_MANIFEST_SHA256,
        "ordered_slot_keys_sha256": extra["baselines"]["ordered_slot_keys_sha256"],
        "evaluator_harness_sha256": HARNESS_SHA256,
        "n20_evaluator_core_sha256": N20_CORE_SHA256,
        "preflight_sha256": sha256_file(PREFLIGHT_PATH),
        "core_preflight_sha256": sha256_file(CORE_PREFLIGHT_PATH),
        "historical_baselines": extra["baselines"]["baselines"],
        "historical_m3_harness_binding": extra["baselines"]["historical_m3_harness_binding"],
        "historical_m0_live_model_tree": extra["baselines"]["m0_live_model_tree"],
        "historical_m0": {"summary_sha256": M0_SUMMARY_SHA256, "trajectories_sha256": M0_TRAJECTORIES_SHA256, "successes": 20, "total": 40},
        "historical_m0_runtime_limit": extra["baselines"]["vllm_version_historical_binding_note"],
        "historical_runtime_source_modules": extra["baselines"]["runtime_source_modules"],
        "evaluation_settings_sha256": canonical_sha(extra["manifest"]["evaluation"]),
        "runtime": extra["versions"],
        "resource_snapshot_sha256": canonical_sha(fresh_resources),
        "resource_snapshot_file_sha256": resource_file_sha,
        "trajectory_target": 40,
        "max_generation_requests": MAX_GENERATION_REQUESTS,
        "optimizer_updates": 0,
        "grpo_updates": 0,
        "retry_or_resume": False,
        "consumed_unix": time.time(),
    }
    claim_sha = hashlib.sha256((json.dumps(claim, sort_keys=True, indent=2, ensure_ascii=False) + "\n").encode()).hexdigest()
    core_preflight["free_bytes"] = int(fresh_resources["disk_free_bytes"])
    core_preflight["evaluator_script_sha256"] = N20_CORE_SHA256
    _set_core_globals(core, candidate, runtime, extra, claim_sha)
    actual_claim_sha = write_exclusive_json(CLAIM_PATH, claim)
    if actual_claim_sha != claim_sha:
        raise Task118Error("durable Task118 claim hash mismatch; claim is consumed and must not be retried")

    try:
        entries = extra["manifest"]["entries"]
        rows = extra["rows"]
        heldout_rows = {task: rows[task] for task in extra["split"]["heldout_eval_task_ids"]}
        core.run_base(extra["manifest"], entries, heldout_rows, core_preflight)
        summary_path = RUN_ROOT / "summary.json"
        trajectory_path = RUN_ROOT / "trajectories.jsonl"
        event_path = RUN_ROOT / "events.jsonl"
        if not summary_path.is_file() or not trajectory_path.is_file() or not event_path.is_file():
            raise Task118Error("Task86 core returned without required Task118 run evidence")
        summary = json.loads(summary_path.read_text(encoding="utf-8"))
        candidate_rows = _load_historical_trajectories(trajectory_path, sha256_file(trajectory_path), extra["baselines"]["ordered_slot_keys"])
        model_calls = validate_completed_summary(summary, candidate_rows)
        event_rows = [json.loads(line) for line in event_path.read_text(encoding="utf-8").splitlines() if line.strip()]
        request_events = [row for row in event_rows if row.get("event") == "target_model_generation_request_attempt"]
        if len(request_events) != int(summary["model_calls"]) or len(request_events) > MAX_GENERATION_REQUESTS:
            raise Task118Error("Task118 event request count disagrees with summary or exceeds 320")
        maps = {**extra["baselines"]["baseline_trajectory_maps"], "M2_POSTHOC_CANDIDATE": candidate_rows}
        transition_rows = build_transition_rows(maps, "M2_POSTHOC_CANDIDATE")
        csv_path = RUN_ROOT / "TASK118_PAIRED_TRANSITIONS.csv"
        with csv_path.open("x", encoding="utf-8", newline="") as stream:
            writer = csv.DictWriter(stream, fieldnames=["candidate", "comparator", "both_success", "comparator_only", "candidate_only", "both_fail"])
            writer.writeheader()
            writer.writerows(transition_rows)
            stream.flush()
            os.fsync(stream.fileno())
        task_rows = []
        for task in extra["baselines"]["heldout_task_ids"]:
            row = {"task_id": task}
            for name, mp in maps.items():
                row[name] = sum(value for key, value in mp.items() if key[0] == task)
            task_rows.append(row)
        result_receipt = {
            "schema": "TASK118_POSTHOC_DEV40_EVAL_RECEIPT_V1",
            "status": "TASK118_POSTHOC_DEV40_EVAL_COMPLETE",
            "claim_sha256": claim_sha,
            "model": candidate,
            "manifest_sha256": FROZEN_MANIFEST_SHA256,
            "evaluator_harness_sha256": HARNESS_SHA256,
            "n20_evaluator_core_sha256": N20_CORE_SHA256,
            "summary_sha256": sha256_file(summary_path),
            "trajectories_sha256": sha256_file(trajectory_path),
            "events_sha256": sha256_file(event_path),
            "paired_transitions_sha256": sha256_file(csv_path),
            "successes": int(summary["success_count"]),
            "total": 40,
            "success_rate": float(summary["success_rate"]),
            "generation_requests": model_calls,
            "diagnostics": {
                key: summary.get(key)
                for key in ("parser_failure_count", "runtime_failure_count", "timeout_count", "mean_turns")
            },
            "historical_baselines": {name: record["successes"] for name, record in HISTORICAL_EXPECTATIONS.items()},
            "task_level_successes": task_rows,
            "scope_limit": "single run on repeatedly observed in-pool DEV40; no blind/generalization claim",
        }
        write_exclusive_json(COMPLETION_PATH, result_receipt)
        print(json.dumps({
            "status": result_receipt["status"], "successes": result_receipt["successes"], "total": 40,
            "success_rate": result_receipt["success_rate"], "model_calls": result_receipt["generation_requests"],
            "candidate_vs_m0": transition_rows[0], "candidate_vs_m2": transition_rows[1],
            "candidate_vs_m3": transition_rows[2], "claim_sha256": claim_sha,
        }, sort_keys=True, indent=2), flush=True)
    except Exception as exc:
        failure = {
            "schema": "TASK118_EVAL_FAILURE_V1",
            "status": "FAILED / ONE_SHOT_CONSUMED",
            "claim_sha256": claim_sha,
            "error_type": type(exc).__name__,
            "error": str(exc),
            "failed_unix": time.time(),
            "run_root_exists": RUN_ROOT.exists(),
            "summary_exists": (RUN_ROOT / "summary.json").is_file(),
            "trajectories_exists": (RUN_ROOT / "trajectories.jsonl").is_file(),
            "events_exists": (RUN_ROOT / "events.jsonl").is_file(),
        }
        if not FAILURE_PATH.exists():
            write_exclusive_json(FAILURE_PATH, failure)
        raise


def _self_test() -> None:
    keys = [(f"task{i}", seed, slot) for i in range(10) for seed, slot in ((311, 0), (311, 1), (313, 0), (313, 1))]
    left = {key: int(i % 2 == 0) for i, key in enumerate(keys)}
    right = dict(left)
    assert len(set(keys)) == 40 and pair_counts(left, right) == {"both_success": 20, "m0_only": 0, "m2_only": 0, "both_fail": 20}
    assert canonical_sha({"x": 1}) == canonical_sha({"x": 1})
    print(json.dumps({"status": "TASK118_CPU_SELF_TEST_PASS", "checks": 3}, sort_keys=True))


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--mode", choices=("self-test", "preflight", "launch"), required=True)
    args = parser.parse_args()
    if args.mode == "self-test":
        _self_test()
    elif args.mode == "preflight":
        mode_preflight()
    else:
        mode_launch()


if __name__ == "__main__":
    try:
        main()
    except Exception as exc:
        claimed = CLAIM_PATH.exists()
        status = "FAILED / ONE_SHOT_CONSUMED" if claimed else "PRECLAIM_BLOCKED"
        record = {
            "status": status,
            "error_type": type(exc).__name__,
            "error": str(exc),
            "time_unix": time.time(),
            "claim_exists": claimed,
        }
        if claimed and not FAILURE_PATH.exists():
            try:
                write_exclusive_json(FAILURE_PATH, record)
            except Exception:
                pass
        print(json.dumps(record, sort_keys=True), file=sys.stderr, flush=True)
        raise
