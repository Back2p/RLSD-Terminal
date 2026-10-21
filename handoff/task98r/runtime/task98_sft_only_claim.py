"""Independent Task98 SFT-only claim and terminal-receipt contracts.

This contract does not alter or broaden TASK98_SFT_GRPO_ATOMIC_CLAIM_V1.
It only validates an externally-created one-shot SFT authorization; it never
creates or consumes a claim by mutation.
"""
from __future__ import annotations

import json
import os
import platform
from pathlib import Path
import subprocess
import sys
from typing import Any, Mapping

from task98_executor_common import (
    GIT_SHA_RE, SHA256_RE, canonical_sha, read_json, require_real_file,
    sha256_file,
)
from task98_identity import (
    DATASET_SHA256, MANIFEST_SHA256, M0_CONFIG_SHA256, M0_RECEIPT_SHA256,
    M0_TREE_SHA256,
)
from task98_provenance import TREE_HASH_ALGORITHM, artifact_tree_identity

SFT_ONLY_CLAIM_SCHEMA = "TASK98_SFT_ONLY_CLAIM_V1"
SFT_ONLY_AUTHORIZED_STAGES = ["SFT"]
SFT_ONLY_CLAIM_SHA_ENV = "TASK98_SFT_ONLY_CLAIM_SHA256"
SFT_ONLY_RECEIPT_SCHEMA = "TASK98_SFT_ONLY_COMPLETION_V1"
SFT_ONLY_COMPLETE = "SFT_ONLY_COMPLETE"
SFT_ONLY_CLAIM_CONSUMED_SCHEMA = "TASK98_SFT_ONLY_CLAIM_CONSUMED_V1"

SFT_RUNTIME_FILES = (
    "handoff/task98/runtime/task98_sft_batch.py",
    "handoff/task98r/runtime/task98_executor_common.py",
    "handoff/task98r/runtime/task98_identity.py",
    "handoff/task98r/runtime/task98_provenance.py",
    "handoff/task98r/runtime/task98_sft_runtime.py",
    "handoff/task98r/runtime/task98_sft_executor.py",
    "handoff/task98r/runtime/task98_sft_only_claim.py",
    "handoff/task98r/runtime/task98_sft_only_launcher.py",
    "handoff/task98r/config/task98_sft_config.json",
    "handoff/task109/config/task98_sft_stage.json",
    "handoff/task110/config/task98_sft_only_dependencies.json",
    "handoff/task110/config/task98_sft_only_resource_budget.json",
    "handoff/task110/config/TASK98_SFT_ONLY_CLAIM_V1.schema.json",
    "handoff/task114/runtime/task114_fsdp_v1.py",
    "handoff/task114/runtime/task114_sft_launcher.py",
    "handoff/task114/runtime/sitecustomize.py",
    "handoff/task114/config/task114_fsdp_v1_runtime.json",
    "handoff/task114/patches/transformers-4.53.0-fsdp-v1.patch",
)


def _git(repo_root: Path, *args: str) -> str:
    result = subprocess.run(
        ["git", "-C", str(repo_root), *args],
        check=True, capture_output=True, text=True,
    )
    return result.stdout.strip()


def resolve_clean_source_commit(repo_root: Path) -> str:
    """Require a full commit and a clean source tree for immutable binding."""
    root = Path(repo_root).resolve(strict=True)
    commit = _git(root, "rev-parse", "--verify", "HEAD^{commit}")
    if not GIT_SHA_RE.fullmatch(commit):
        raise ValueError("SFT-only source must resolve to a full 40-character Git commit")
    status = _git(root, "status", "--porcelain=v1", "--untracked-files=all")
    if status:
        raise ValueError("SFT-only source checkout must be clean before claim validation")
    return commit


def consumed_marker_path(claim_path: Path) -> Path:
    """Return the immutable sibling marker that prevents claim replay."""
    return Path(f"{Path(claim_path)}.consumed.json")


def dependency_identity(repo_root: Path, dependency_manifest: Path) -> dict[str, Any]:
    """Hash the lock and compare installed package metadata without loading a model."""
    from importlib import metadata

    lock_path = Path(dependency_manifest).resolve(strict=True)
    lock = read_json(lock_path, "Task110 dependency lock")
    if lock.get("schema") != "task98_sft_only_dependency_lock_v1":
        raise ValueError("Task110 dependency-lock schema mismatch")
    actual_python = sys.version.split()[0]
    if actual_python != lock.get("python"):
        raise RuntimeError(
            f"Task110 Python version mismatch: expected {lock.get('python')}, got {actual_python}")
    expected_platform = lock.get("runtime_platform")
    actual_platform = f"{platform.system().lower()}-{platform.machine().lower()}"
    if actual_platform != expected_platform:
        raise RuntimeError(
            f"Task110 platform mismatch: expected {expected_platform}, got {actual_platform}")
    packages = lock.get("packages")
    if not isinstance(packages, Mapping) or not packages:
        raise ValueError("Task110 dependency lock has no package pins")
    actual: dict[str, str] = {}
    for name, expected_version in packages.items():
        try:
            actual[name] = metadata.version(name)
        except metadata.PackageNotFoundError as exc:
            raise RuntimeError(f"Task110 required dependency is missing: {name}") from exc
        if actual[name] != expected_version:
            raise RuntimeError(
                f"Task110 dependency mismatch for {name}: expected {expected_version}, got {actual[name]}")
    import importlib.util
    module_files: dict[str, str] = {}
    module_names = {
        "torch": "torch",
        "transformers": "transformers",
        "transformers.trainer": "transformers.trainer",
        "peft": "peft",
        "accelerate": "accelerate",
    }
    for label, module_name in module_names.items():
        spec = importlib.util.find_spec(module_name)
        origin = getattr(spec, "origin", None) if spec is not None else None
        if not isinstance(origin, str) or not Path(origin).is_file():
            raise RuntimeError(f"Task110 cannot identify installed dependency source: {module_name}")
        module_files[label] = sha256_file(Path(origin))
    return {
        "manifest_path": str(lock_path),
        "manifest_sha256": sha256_file(lock_path),
        "python": actual_python,
        "packages": actual,
        "module_files": module_files,
        "module_bundle_sha256": canonical_sha(module_files),
    }


def runtime_file_identity(repo_root: Path) -> dict[str, Any]:
    root = Path(repo_root).resolve(strict=True)
    files: dict[str, str] = {}
    for relative in SFT_RUNTIME_FILES:
        path = root / relative
        if path.is_symlink() or not path.is_file():
            raise FileNotFoundError(f"Task110 runtime file missing or indirect: {relative}")
        files[relative] = sha256_file(path)
    return {"files": files, "bundle_sha256": canonical_sha(files)}


def build_sft_only_binding(*, repo_root: Path, input_bindings: Mapping[str, Any],
                           dependency_manifest: Path, run_root: Path) -> dict[str, Any]:
    """Construct the exact immutable payload a future Supervisor claim must bind."""
    root = Path(repo_root).resolve(strict=True)
    commit = resolve_clean_source_commit(root)
    deps = dependency_identity(root, dependency_manifest)
    runtime = runtime_file_identity(root)
    run_root_abs = Path(run_root)
    if not run_root_abs.is_absolute():
        raise ValueError("Task110 SFT-only run root must be absolute")
    run_root_normalized = Path(os.path.abspath(str(run_root_abs)))
    merged = dict(input_bindings)
    merged.update({
        "source_commit_sha": commit,
        "runtime_files": runtime["files"],
        "runtime_bundle_sha256": runtime["bundle_sha256"],
        "dependency_manifest_sha256": deps["manifest_sha256"],
        "dependency_versions": {"python": deps["python"], **deps["packages"]},
        "dependency_module_bundle_sha256": deps["module_bundle_sha256"],
        "seed": 17,
        "world_size": 8,
        "task98_run_root": str(run_root_normalized),
    })
    # Task114 extends only the immutable runtime binding inside the existing
    # SFT-only one-shot contract; authorized stages and retry semantics stay fixed.
    if os.environ.get("TASK114_RUNTIME_ENFORCE") == "1":
        from task114_fsdp_v1 import runtime_binding_from_env
        merged["task114_fsdp_runtime"] = runtime_binding_from_env()
    expected_static = {
        "dataset_sha256": DATASET_SHA256,
        "data_manifest_sha256": MANIFEST_SHA256,
        "m0_tree_sha256": M0_TREE_SHA256,
        "m0_receipt_sha256": M0_RECEIPT_SHA256,
        "m0_config_sha256": M0_CONFIG_SHA256,
        "seed": 17,
        "world_size": 8,
    }
    for key, expected in expected_static.items():
        if merged.get(key) != expected:
            raise ValueError(f"Task110 SFT-only frozen binding mismatch: {key}")
    if not SHA256_RE.fullmatch(str(merged.get("task98_sft_config_sha256", ""))):
        raise ValueError("Task110 SFT-only binding lacks the science-config SHA256")
    if not SHA256_RE.fullmatch(str(merged.get("task109_sft_stage_config_sha256", ""))):
        raise ValueError("Task110 SFT-only binding lacks the SFT stage-config SHA256")
    return merged


def validate_sft_only_claim(claim_path: Path, *, run_root: Path,
                            expected_binding: Mapping[str, Any],
                            expected_claim_sha_env: str = SFT_ONLY_CLAIM_SHA_ENV,
                            allow_consumed: bool = False) -> dict[str, Any]:
    """Validate an externally approved exact-SFT claim; never create/rewrite it."""
    claim_file = require_real_file(claim_path, "Task98 SFT-only claim")
    actual_sha = sha256_file(claim_file)
    supplied = os.environ.get(expected_claim_sha_env, "")
    if not SHA256_RE.fullmatch(supplied) or supplied != actual_sha:
        raise PermissionError("SFT-only launcher is not bound to the exact persisted SFT-only claim")
    claim = read_json(claim_file, "Task98 SFT-only claim")
    expected_top = {
        "schema", "contract_version", "claim_id", "authorized_stages", "one_shot",
        "binding", "authorization", "resource_authorization",
    }
    if set(claim) != expected_top:
        raise ValueError("Task98 SFT-only claim has missing or unrecognized top-level fields")
    if claim.get("schema") != SFT_ONLY_CLAIM_SCHEMA or claim.get("contract_version") != 1:
        raise ValueError("Task98 SFT-only claim schema/version mismatch; atomic claims are not accepted")
    claim_id = claim.get("claim_id")
    if not isinstance(claim_id, str) or not claim_id.strip():
        raise ValueError("Task98 SFT-only claim_id is missing")
    if claim.get("authorized_stages") != SFT_ONLY_AUTHORIZED_STAGES:
        raise PermissionError('Task98 SFT-only authorized_stages must equal exactly ["SFT"]')
    one_shot = claim.get("one_shot")
    if (not isinstance(one_shot, Mapping)
            or set(one_shot) != {"max_attempts", "retry", "resume"}
            or type(one_shot.get("max_attempts")) is not int
            or one_shot.get("max_attempts") != 1
            or one_shot.get("retry") is not False
            or one_shot.get("resume") is not False):
        raise PermissionError("Task98 SFT-only claim must authorize one attempt with retry/resume disabled")
    binding = claim.get("binding")
    if not isinstance(binding, Mapping) or dict(binding) != dict(expected_binding):
        raise ValueError("Task98 SFT-only claim immutable binding mismatch")
    source_commit = binding.get("source_commit_sha")
    if not isinstance(source_commit, str) or not GIT_SHA_RE.fullmatch(source_commit):
        raise ValueError("Task98 SFT-only claim must bind the full source commit SHA")
    expected_run_root = str(Path(run_root).resolve(strict=False))
    if binding.get("task98_run_root") != expected_run_root:
        raise ValueError("Task98 SFT-only claim run-root mismatch")
    marker_path = consumed_marker_path(claim_file)
    marker_exists = marker_path.exists() or marker_path.is_symlink()
    if marker_exists and not allow_consumed:
        raise PermissionError("Task98 SFT-only claim has already been consumed; no retry/resume")
    if allow_consumed:
        if not marker_exists:
            raise PermissionError("Task98 SFT-only worker requires the one-shot consumed marker")
        marker = read_json(require_real_file(marker_path, "Task98 SFT-only consumed marker"),
                           "Task98 SFT-only consumed marker")
        expected_marker = {
            "schema": SFT_ONLY_CLAIM_CONSUMED_SCHEMA,
            "status": "SFT_ONLY_CLAIM_CONSUMED",
            "claim_id": claim_id,
            "claim_sha256": actual_sha,
            "source_commit_sha": source_commit,
            "run_root": expected_run_root,
            "retry": False,
            "resume": False,
        }
        if marker != expected_marker:
            raise PermissionError("Task98 SFT-only consumed marker identity mismatch")
    authorization = claim.get("authorization")
    if (not isinstance(authorization, Mapping)
            or set(authorization) != {"authorization_id", "approved_by"}
            or not isinstance(authorization.get("authorization_id"), str)
            or not authorization["authorization_id"].strip()
            or not isinstance(authorization.get("approved_by"), str)
            or not authorization["approved_by"].strip()):
        raise PermissionError("Task98 SFT-only claim lacks a separately identifiable authorization")
    resources = claim.get("resource_authorization")
    gpu_uuids = resources.get("gpu_uuids") if isinstance(resources, Mapping) else None
    if (not isinstance(resources, Mapping)
            or set(resources) != {"owner", "exclusive", "gpu_uuids"}
            or resources.get("exclusive") is not True
            or resources.get("owner") != "ywj"
            or not isinstance(gpu_uuids, list)
            or len(gpu_uuids) != 8
            or any(not isinstance(value, str) or not value.strip() for value in gpu_uuids)
            or len(set(gpu_uuids)) != 8):
        raise PermissionError("SFT-only claim must separately bind exclusive authorization for eight GPUs")
    return {
        "claim": claim,
        "claim_id": claim_id,
        "claim_sha256": actual_sha,
        "claim_schema": SFT_ONLY_CLAIM_SCHEMA,
        "source_commit_sha": source_commit,
        "authorized_stages": list(SFT_ONLY_AUTHORIZED_STAGES),
        "binding": dict(binding),
        "resource_authorization": dict(resources),
        "consumed_marker_path": str(marker_path),
        "consumed": marker_exists,
    }


def validate_sft_only_completion_receipt(receipt: Mapping[str, Any], *,
                                         expected_binding: Mapping[str, Any],
                                         claim_sha256: str | None = None,
                                         run_started_sha256: str | None = None,
                                         receipt_path: Path | None = None) -> dict[str, Any]:
    """Verify a future SFT-only adapter as a terminal artifact, not as M2-prime."""
    if receipt.get("schema") != SFT_ONLY_RECEIPT_SCHEMA or receipt.get("status") != SFT_ONLY_COMPLETE:
        raise ValueError("Task98 receipt is not a terminal SFT_ONLY_COMPLETE receipt")
    if receipt.get("authorized_stages") != SFT_ONLY_AUTHORIZED_STAGES:
        raise ValueError("Task98 SFT-only receipt contains authorization beyond SFT")
    if receipt.get("model_role") != "TASK98_SFT_LORA_ADAPTER":
        raise ValueError("SFT-only adapter must not be labeled M2-prime")
    if receipt.get("source_commit_sha") != expected_binding.get("source_commit_sha"):
        raise ValueError("Task98 SFT-only receipt source commit differs from its claim binding")
    if receipt.get("binding") != dict(expected_binding):
        raise ValueError("Task98 SFT-only receipt binding mismatch")
    if claim_sha256 is not None and receipt.get("sft_only_claim_sha256") != claim_sha256:
        raise ValueError("Task98 SFT-only receipt is not bound to the exact claim")
    if run_started_sha256 is not None and receipt.get("run_started_sha256") != run_started_sha256:
        raise ValueError("Task98 SFT-only receipt is not bound to the run-start receipt")
    if (type(receipt.get("optimizer_updates")) is not int or receipt["optimizer_updates"] != 34
            or type(receipt.get("trainer_global_step")) is not int
            or receipt["trainer_global_step"] != 34):
        raise ValueError("Task98 SFT-only receipt must bind exactly 34 Trainer updates")
    expected_science_fields = {
        "seed": 17, "world_size": 8, "epochs": 1,
        "per_device_batch_size": 1, "gradient_accumulation_steps": 1,
        "optimizer": "adamw_torch", "learning_rate": 5e-5,
        "lora": {
            "r": 8, "alpha": 16, "dropout": 0.0,
            "target_modules": ["q_proj", "k_proj", "v_proj", "o_proj"],
            "bias": "none",
        },
    }
    for field, expected in expected_science_fields.items():
        actual = receipt.get(field)
        if field == "learning_rate":
            if type(actual) not in (int, float) or float(actual) != expected:
                raise ValueError("Task98 SFT-only receipt learning rate differs from the frozen config")
        elif actual != expected:
            raise ValueError(f"Task98 SFT-only receipt science configuration mismatch: {field}")
    if receipt.get("optimizer_update_source") != "installed_Transformers_Trainer_resolution":
        raise ValueError("Task98 SFT-only update count lacks installed Trainer provenance")
    plan = receipt.get("resolved_trainer_plan")
    if not isinstance(plan, Mapping):
        raise ValueError("Task98 SFT-only receipt lacks the resolved Trainer plan")
    for field in ("train_dataloader_steps", "optimizer_updates_per_epoch", "max_steps"):
        if type(plan.get(field)) is not int or plan[field] != 34:
            raise ValueError(f"Task98 SFT-only Trainer plan mismatch: {field}")
    if type(plan.get("gradient_accumulation_steps")) is not int or plan["gradient_accumulation_steps"] != 1:
        raise ValueError("Task98 SFT-only Trainer accumulation mismatch")
    apply_counts = receipt.get("optimizer_apply_counts_by_rank")
    if (not isinstance(apply_counts, Mapping)
            or set(apply_counts) != {str(rank) for rank in range(8)}
            or any(type(value) is not int or value != 34 for value in apply_counts.values())):
        raise ValueError("Task98 SFT-only receipt lacks 34 optimizer.apply events on all eight ranks")
    rank_records = receipt.get("rank_training_updates")
    expected_ranks = [
        {"rank": rank, "optimizer_step_applies": 34, "trainer_global_step": 34}
        for rank in range(8)
    ]
    if rank_records != expected_ranks:
        raise ValueError("Task98 SFT-only receipt lacks the eight exact rank update records")
    for key, expected in (
        ("base_model_tree_sha256", M0_TREE_SHA256),
        ("base_model_receipt_sha256", M0_RECEIPT_SHA256),
        ("base_model_config_sha256", M0_CONFIG_SHA256),
        ("dataset_sha256", DATASET_SHA256),
        ("data_manifest_sha256", MANIFEST_SHA256),
        ("real_action_examples", 265), ("unique_rollouts", 48),
        ("task_coverage", 10), ("action_tokens", 26654),
        ("padding_rows", 7), ("merge", 0), ("grpo", 0),
        ("evaluation", 0), ("generation_requests", 0),
    ):
        if receipt.get(key) != expected:
            raise ValueError(f"Task98 SFT-only completion receipt mismatch: {key}")
    adapter_root = Path(str(receipt.get("adapter_root", "")))
    expected_adapter = Path(str(expected_binding.get("task98_run_root", ""))) / "adapter"
    if (not expected_adapter.is_absolute()
            or adapter_root.resolve(strict=False) != expected_adapter.resolve(strict=False)):
        raise ValueError("Task98 SFT-only adapter path is not the adapter under its unique run root")
    identity = artifact_tree_identity(adapter_root)
    if (identity["algorithm"] != TREE_HASH_ALGORITHM
            or identity["tree_sha256"] != receipt.get("adapter_tree_sha256")
            or identity["files"] != receipt.get("adapter_files")
            or identity["bytes"] != receipt.get("adapter_bytes")):
        raise ValueError("Task98 SFT-only adapter tree differs from its immutable receipt")
    adapter_weights = [
        row for row in identity["files"]
        if row["path"] in {"adapter_model.safetensors", "adapter_model.bin"}
        and type(row["size_bytes"]) is int and row["size_bytes"] > 0
    ]
    if not adapter_weights:
        raise ValueError("Task98 SFT-only adapter tree lacks a non-empty PEFT weight file")
    adapter_config = read_json(adapter_root / "adapter_config.json", "Task98 SFT-only PEFT adapter config")
    lora = adapter_config.get("peft_config", adapter_config)
    if isinstance(lora, list):
        if len(lora) != 1 or not isinstance(lora[0], Mapping):
            raise ValueError("Task98 SFT-only adapter must contain one LoRA config")
        lora = lora[0]
    target_modules = lora.get("target_modules") if isinstance(lora, Mapping) else None
    if isinstance(target_modules, (list, tuple)):
        target_modules = set(target_modules)
    if (not isinstance(lora, Mapping)
            or str(lora.get("peft_type", "")).upper() != "LORA"
            or str(lora.get("task_type", "")).upper() not in {"CAUSAL_LM", "TASKTYPE.CAUSAL_LM"}
            or lora.get("r") != 8 or lora.get("lora_alpha") != 16
            or float(lora.get("lora_dropout", -1)) != 0.0
            or target_modules != {"q_proj", "k_proj", "v_proj", "o_proj"}):
        raise ValueError("Task98 SFT-only adapter config differs from the frozen LoRA contract")
    configured_base = lora.get("base_model_name_or_path")
    expected_m0 = expected_binding.get("m0_model_root")
    if configured_base not in (None, "") and configured_base != expected_m0:
        raise ValueError("Task98 SFT-only adapter config names a parent other than frozen M0")
    for field in ("sft_only_claim_sha256", "run_started_sha256", "task98_sft_config_sha256"):
        if not SHA256_RE.fullmatch(str(receipt.get(field, ""))):
            raise ValueError(f"Task98 SFT-only receipt has an invalid {field}")
    if receipt.get("task98_sft_config_sha256") != expected_binding.get("task98_sft_config_sha256"):
        raise ValueError("Task98 SFT-only receipt uses a different science configuration")
    receipt_sha = None
    if receipt_path is not None:
        path = require_real_file(Path(receipt_path), "Task98 SFT-only completion receipt")
        stored = read_json(path, "Task98 SFT-only completion receipt")
        if dict(stored) != dict(receipt):
            raise ValueError("Task98 SFT-only completion receipt changed on disk")
        receipt_sha = sha256_file(path)
        ledger_path = path.parent / "sft_only_events.jsonl"
        ledger = require_real_file(ledger_path, "Task98 SFT-only event ledger")
        matching = []
        for raw in ledger.read_text(encoding="utf-8").splitlines():
            if not raw.strip():
                continue
            try:
                event = json.loads(raw)
            except json.JSONDecodeError as exc:
                raise ValueError("Task98 SFT-only event ledger has invalid JSON") from exc
            if (event.get("event") == "sft_only_complete"
                    and event.get("receipt_sha256") == receipt_sha
                    and event.get("adapter_tree_sha256") == identity["tree_sha256"]
                    and event.get("claim_sha256") == receipt.get("sft_only_claim_sha256")):
                matching.append(event)
        if len(matching) != 1:
            raise ValueError("Task98 SFT-only receipt lacks exactly one matching completion event")
    return {
        "status": "SFT_ONLY_RECEIPT_VALID_FOR_SEPARATE_MERGE_AUTHORIZATION",
        "model_role": "TASK98_SFT_LORA_ADAPTER",
        "authorized_stages": ["SFT"],
        "adapter_root": str(adapter_root.resolve(strict=True)),
        "adapter_tree_sha256": identity["tree_sha256"],
        "sft_receipt_sha256": canonical_sha(dict(receipt)),
        "sft_receipt_file_sha256": receipt_sha,
        "merge_authorized": False,
        "grpo_authorized": False,
    }
