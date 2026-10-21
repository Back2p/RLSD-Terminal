#!/usr/bin/env python3
"""Task98 expanded-SFT stage executor.

Import and preflight are model-free. The distributed worker accepts only a
new, separately-authorized Task98 atomic claim; this module never creates a
claim or dispatches training. Intermediate checkpoints remain disabled, in
accordance with the frozen Task98 science config.
"""
from __future__ import annotations

from dataclasses import dataclass
import hashlib
import json
import math
import os
from pathlib import Path
import sys
import time
from typing import Any, Mapping

HERE = Path(__file__).resolve().parent
HANDOFF = HERE.parents[1]
TASK98_BASE_RUNTIME = HANDOFF / "task98" / "runtime"
TASK109_CONFIG = HANDOFF / "task109" / "config"
for _root in (str(TASK98_BASE_RUNTIME), str(HERE)):
    if _root not in sys.path:
        sys.path.insert(0, _root)

from task98_executor_common import (  # noqa: E402
    SHA256_RE, append_jsonl_fsync, read_json, reject_symlink_components, sha256_file,
    validate_training_claim, write_json_exclusive,
)
from task98_identity import (  # noqa: E402
    DATASET_SHA256, MANIFEST_SHA256, M0_CONFIG_SHA256, M0_RECEIPT_SHA256,
    M0_TREE_SHA256, TASK86_SFT_CONFIG_SHA256, validate_task98_frozen_data,
    validate_task98_sft_config, verify_m0_tree,
)
from task98_sft_runtime import (  # noqa: E402
    Task98ActionCollator, build_task98_training_dataset,
    make_resolved_training_plan, make_task98_trainer,
)

SFT_STAGE_CONFIG = TASK109_CONFIG / "task98_sft_stage.json"
MERGE_STAGE_CONFIG = TASK109_CONFIG / "task98_merge_stage.json"
EXPECTED_REAL_EXAMPLES = 265
EXPECTED_ROLLOUTS = 48
EXPECTED_ACTION_TOKENS = 26_654
EXPECTED_PADDING_ROWS = 7
EXPECTED_DATASET_ROWS = 272
EXPECTED_WORLD_SIZE = 8
EXPECTED_UPDATES = 34
EXPECTED_LORA = {
    "r": 8,
    "alpha": 16,
    "dropout": 0.0,
    "target_modules": ["q_proj", "k_proj", "v_proj", "o_proj"],
    "bias": "none",
}
SFT_STATUS = "TASK98_SFT_COMPLETE"
SFT_RECEIPT_NAME = "TASK98_SFT_RECEIPT.json"
RUN_STARTED_NAME = "TASK98_RUN_STARTED.json"
EVENTS_NAME = "sft_events.jsonl"
SFT_ONLY_STATUS = "SFT_ONLY_COMPLETE"
SFT_ONLY_RECEIPT_NAME = "TASK98_SFT_ONLY_COMPLETION_RECEIPT.json"
SFT_ONLY_RUN_STARTED_NAME = "TASK98_SFT_ONLY_RUN_STARTED.json"
SFT_ONLY_EVENTS_NAME = "sft_only_events.jsonl"
ADAPTER_DIRNAME = "adapter"


@dataclass(frozen=True)
class SFTPaths:
    dataset: Path
    manifest: Path
    m0_root: Path
    m0_receipt: Path
    m0_config: Path
    task86_parent_config: Path
    task98_sft_config: Path
    claim_path: Path
    run_root: Path
    sft_stage_config: Path = SFT_STAGE_CONFIG
    merge_stage_config: Path = MERGE_STAGE_CONFIG


def _absolute(path: Path, label: str, *, allow_missing: bool = False) -> Path:
    target = Path(path)
    return reject_symlink_components(target, f"Task98 {label}", allow_missing=allow_missing)


def _load_stage_config(path: Path, expected_schema: str) -> tuple[dict[str, Any], str]:
    source = _absolute(path, "stage-config")
    if not source.is_file():
        raise FileNotFoundError(f"Task98 stage config is missing: {source}")
    value = read_json(source, "Task98 stage config")
    if value.get("schema") != expected_schema:
        raise ValueError("Task98 stage config schema mismatch")
    return value, sha256_file(source)


def _validate_stage_configs(paths: SFTPaths, frozen_sft_sha: str, *,
                            require_merge_stage_config: bool = True) -> dict[str, Any]:
    sft, sft_sha = _load_stage_config(paths.sft_stage_config, "task109_task98_sft_stage_v1")
    merge = merge_sha = None
    if require_merge_stage_config:
        merge, merge_sha = _load_stage_config(paths.merge_stage_config, "task109_task98_merge_stage_v1")
    if sft.get("task98_sft_config_sha256") != frozen_sft_sha:
        raise ValueError("Task109 SFT stage config does not bind the frozen Task98 science config")
    configured_sft_path = sft.get("task98_sft_config_path")
    if (not isinstance(configured_sft_path, str)
            or not configured_sft_path.strip()
            or (Path(paths.sft_stage_config).resolve(strict=True).parent / configured_sft_path).resolve(strict=False)
            != paths.task98_sft_config.resolve(strict=True)):
        raise ValueError("Task109 SFT stage config path does not resolve to the validated science config")
    if require_merge_stage_config and merge.get("task98_sft_config_sha256") != frozen_sft_sha:
        raise ValueError("Task109 merge stage config does not bind the frozen Task98 science config")
    expected_sft = {
        "dataset_sha256": DATASET_SHA256,
        "data_manifest_sha256": MANIFEST_SHA256,
        "m0_tree_sha256": M0_TREE_SHA256,
        "m0_receipt_sha256": M0_RECEIPT_SHA256,
        "m0_config_sha256": M0_CONFIG_SHA256,
        "world_size": EXPECTED_WORLD_SIZE,
        "epochs": 1,
        "per_device_batch_size": 1,
        "gradient_accumulation_steps": 1,
        "expected_optimizer_updates": EXPECTED_UPDATES,
        "optimizer": "adamw_torch",
        "learning_rate": 5e-5,
        "lr_scheduler_type": "constant",
        "warmup_steps": 0,
        "weight_decay": 0.0,
        "max_grad_norm": 1.0,
        "precision": "bf16",
        "gradient_checkpointing": False,
        "loss_reduction": "global mean of per-example mean action-token cross-entropy; zero-weight padding excluded",
        "seed": 17,
        "lora": EXPECTED_LORA,
        "fsdp": {
            "strategy": "full_shard auto_wrap",
            "transformer_layer_cls_to_wrap": ["Qwen3DecoderLayer"],
            "use_orig_params": True,
            "activation_checkpointing": True,
        },
        "intermediate_checkpoints": False,
        "resume": False,
    }
    for key, expected in expected_sft.items():
        if sft.get(key) != expected:
            raise ValueError(f"Task109 SFT execution contract changed: {key}")
    expected_merge = {
        "m0_tree_sha256": M0_TREE_SHA256,
        "m0_receipt_sha256": M0_RECEIPT_SHA256,
        "m0_config_sha256": M0_CONFIG_SHA256,
        "input_sft_receipt_status": SFT_STATUS,
        "output_model_role": "TASK98_M2_PRIME",
        "output_relative_path": "models/m2_prime",
        "require_cpu_only": True,
        "overwrite": False,
    }
    if require_merge_stage_config:
        for key, expected in expected_merge.items():
            if merge.get(key) != expected:
                raise ValueError(f"Task109 Merge execution contract changed: {key}")
    result = {"sft": sft, "sft_sha256": sft_sha}
    if require_merge_stage_config:
        result.update({"merge": merge, "merge_sha256": merge_sha})
    return result


def validate_sft_inputs(paths: SFTPaths, *, require_claim_absent: bool,
                        require_run_root_absent: bool,
                        require_merge_stage_config: bool = True) -> dict[str, Any]:
    """Verify frozen data, M0 and configs without loading a model or writing files."""
    path_names = [
        "dataset", "manifest", "m0_root", "m0_receipt", "m0_config",
        "task86_parent_config", "task98_sft_config", "claim_path", "run_root",
        "sft_stage_config",
    ]
    if require_merge_stage_config:
        path_names.append("merge_stage_config")
    canonical = {
        name: _absolute(getattr(paths, name), name,
                        allow_missing=name in {"claim_path", "run_root"})
        for name in path_names
    }
    for name in ("dataset", "manifest", "m0_receipt", "m0_config",
                 "task86_parent_config", "task98_sft_config", "sft_stage_config"):
        if not canonical[name].is_file():
            raise FileNotFoundError(f"Task98 {name} file is missing: {canonical[name]}")
    if require_merge_stage_config and not canonical["merge_stage_config"].is_file():
        raise FileNotFoundError(f"Task98 merge_stage_config file is missing: {canonical['merge_stage_config']}")
    if not canonical["m0_root"].is_dir():
        raise FileNotFoundError("Task98 frozen M0 model directory is missing")
    rows, data_identity = validate_task98_frozen_data(canonical["dataset"], canonical["manifest"])
    model_identity = verify_m0_tree(
        canonical["m0_root"], canonical["m0_receipt"], canonical["m0_config"])
    parent_sha = sha256_file(canonical["task86_parent_config"])
    if parent_sha != TASK86_SFT_CONFIG_SHA256:
        raise ValueError("Task98 parent SFT config differs from the frozen Task86 config")
    science = validate_task98_sft_config(canonical["task98_sft_config"])
    stage_configs = _validate_stage_configs(
        paths, science["config_sha256"],
        require_merge_stage_config=require_merge_stage_config,
    )
    dataset, loader = build_task98_training_dataset(rows, world_size=EXPECTED_WORLD_SIZE)
    actual_data = (
        data_identity.get("dataset_sha256"), data_identity.get("manifest_sha256"),
        data_identity.get("examples"), data_identity.get("unique_rollouts"),
        data_identity.get("action_tokens"),
    )
    if actual_data != (DATASET_SHA256, MANIFEST_SHA256, EXPECTED_REAL_EXAMPLES,
                       EXPECTED_ROLLOUTS, EXPECTED_ACTION_TOKENS):
        raise ValueError("Task98 frozen dataset differs from the 48-rollout/265-Action contract")
    if (loader.get("real_examples"), loader.get("padding_rows"),
            loader.get("dataset_rows"), loader.get("unique_example_ids"),
            loader.get("action_tokens")) != (
                EXPECTED_REAL_EXAMPLES, EXPECTED_PADDING_ROWS, EXPECTED_DATASET_ROWS,
                EXPECTED_DATASET_ROWS, EXPECTED_ACTION_TOKENS):
        raise ValueError("Task98 production Dataset changed the frozen examples, padding or Action mask")
    if require_claim_absent and (canonical["claim_path"].exists() or canonical["claim_path"].is_symlink()):
        raise FileExistsError("Task98 claim path already exists; no reuse, resume or retry")
    if require_run_root_absent and (canonical["run_root"].exists() or canonical["run_root"].is_symlink()):
        raise FileExistsError("Task98 SFT run root already exists; no reuse or overwrite")

    runtime_root = Path(__file__).resolve().parent
    runtime_names = ["task98_sft_executor.py", "task98_executor_common.py",
                     "task98_sft_runtime.py", "task98_identity.py",
                     "task98_provenance.py"]
    if require_merge_stage_config:
        runtime_names.append("task98_merge_executor.py")
    runtime_files = {name: sha256_file(runtime_root / name)
                     for name in runtime_names if (runtime_root / name).is_file()}
    bindings = {
        "dataset_sha256": data_identity["dataset_sha256"],
        "data_manifest_sha256": data_identity["manifest_sha256"],
        "dataset_path": str(canonical["dataset"].resolve(strict=True)),
        "manifest_path": str(canonical["manifest"].resolve(strict=True)),
        "m0_tree_sha256": model_identity["model_tree_sha256"],
        "m0_receipt_sha256": model_identity["receipt_sha256"],
        "m0_config_sha256": model_identity["config_sha256"],
        "m0_model_root": str(canonical["m0_root"].resolve(strict=True)),
        "task98_sft_config_sha256": science["config_sha256"],
        "task86_parent_sft_config_sha256": parent_sha,
        "task109_sft_stage_config_sha256": stage_configs["sft_sha256"],
        "task98_sft_executor_sha256": runtime_files["task98_sft_executor.py"],
        "task98_executor_common_sha256": runtime_files["task98_executor_common.py"],
        "task98_sft_runtime_sha256": runtime_files["task98_sft_runtime.py"],
        "task98_run_root": str(canonical["run_root"].resolve(strict=False)),
    }
    if require_merge_stage_config:
        bindings["task109_merge_stage_config_sha256"] = stage_configs["merge_sha256"]
        bindings["task98_merge_executor_sha256"] = runtime_files["task98_merge_executor.py"]
    rank_rows = math.ceil(loader["dataset_rows"] / EXPECTED_WORLD_SIZE)
    candidate_updates = math.ceil(rank_rows / int(science["config"]["gradient_accumulation_steps"]))
    if candidate_updates != EXPECTED_UPDATES:
        raise ValueError("Task98 candidate update geometry differs from the frozen 34-update plan")
    stage_config_sha256 = {"sft": stage_configs["sft_sha256"]}
    if require_merge_stage_config:
        stage_config_sha256["merge"] = stage_configs["merge_sha256"]
    result = {
        "schema": "task109_task98_sft_preflight_v1",
        "status": "TASK109_SFT_INPUTS_PASS",
        "data_identity": data_identity,
        "m0_identity": model_identity,
        "task86_parent_sft_config_sha256": parent_sha,
        "task98_sft_config_sha256": science["config_sha256"],
        "stage_config_sha256": stage_config_sha256,
        "dataset_loader_identity": loader,
        "candidate_optimizer_updates": candidate_updates,
        "candidate_update_source": "272 padded rows / 8 ranks / batch 1 / accumulation 1; worker re-resolves with installed Trainer",
        "bindings": bindings,
        "runtime_file_sha256": runtime_files,
        "paths": {name: str(value.resolve(strict=False)) for name, value in canonical.items()},
        "model_loads": 0,
        "training_forwards": 0,
        "optimizer_updates": 0,
        "claim_created": False,
        "run_root_created": False,
        "dispatch_called": False,
        "_dataset_object": dataset,
    }
    return result


def public_preflight_record(record: Mapping[str, Any]) -> dict[str, Any]:
    """Remove the in-memory Dataset object before persisting/printing a report."""
    return {key: value for key, value in record.items() if not key.startswith("_")}


def initialize_sft_run_root_once(
    *, claim_path: Path, paths: SFTPaths,
) -> dict[str, Any]:
    """Create the run root only after a future atomic claim has been validated.

    Task109 never calls this function. The controller remains dispatch-disabled
    until a separate execution authorization and live preclaim pass exist.
    """
    record = validate_sft_inputs(paths, require_claim_absent=False,
                                 require_run_root_absent=True)
    claim_info = validate_training_claim(
        claim_path, run_root=paths.run_root,
        expected_binding=record["bindings"],
    )
    root = Path(paths.run_root)
    reject_symlink_components(root.parent, "Task98 run-root parent")
    root.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
    reject_symlink_components(root.parent, "Task98 run-root parent")
    root.mkdir(mode=0o700, exist_ok=False)
    started = {
        "schema": "task98_run_started_v1",
        "status": "TASK98_RUN_STARTED",
        "claim_id": claim_info["claim_id"],
        "claim_sha256": claim_info["claim_sha256"],
        "source_commit_sha": claim_info["source_commit_sha"],
        "bindings": record["bindings"],
        "initial_counters": {"model_loads": 0, "training_forwards": 0,
                              "optimizer_updates": 0, "merge": 0, "generation": 0,
                              "evaluation": 0},
    }
    digest = write_json_exclusive(root / RUN_STARTED_NAME, started)
    return {"status": started["status"], "run_started_sha256": digest,
            "claim_sha256": claim_info["claim_sha256"], "run_root": str(root.resolve())}


def validate_sft_completion_receipt(receipt: Mapping[str, Any], *,
                                    task98_sft_config_sha256: str) -> dict[str, Any]:
    """Strict stage-specific receipt contract consumed by the Merge executor."""
    from task98_provenance import validate_sft_receipt

    normalized = validate_sft_receipt(
        receipt, task98_sft_config_sha256=task98_sft_config_sha256)
    if type(receipt.get("optimizer_updates")) is not int or receipt["optimizer_updates"] != EXPECTED_UPDATES:
        raise ValueError("Task98 SFT receipt must bind exactly 34 Trainer-resolved updates")
    if type(receipt.get("trainer_global_step")) is not int or receipt["trainer_global_step"] != EXPECTED_UPDATES:
        raise ValueError("Task98 SFT receipt has an invalid final Trainer global_step")
    if receipt.get("optimizer_update_source") != "installed_Transformers_Trainer_resolution":
        raise ValueError("Task98 SFT update count is not from the installed Trainer")
    plan = receipt.get("resolved_trainer_plan")
    if not isinstance(plan, Mapping):
        raise ValueError("Task98 SFT receipt lacks the actual resolved Trainer plan")
    for key, expected in (("train_dataloader_steps", EXPECTED_UPDATES),
                          ("optimizer_updates_per_epoch", EXPECTED_UPDATES),
                          ("gradient_accumulation_steps", 1),
                          ("max_steps", EXPECTED_UPDATES)):
        if type(plan.get(key)) is not int or plan[key] != expected:
            raise ValueError(f"Task98 SFT resolved Trainer plan mismatch: {key}")
    apply_counts = receipt.get("optimizer_apply_counts_by_rank")
    if not isinstance(apply_counts, Mapping) or set(apply_counts) != {str(i) for i in range(EXPECTED_WORLD_SIZE)}:
        raise ValueError("Task98 SFT receipt lacks eight-rank optimizer.step evidence")
    if any(type(value) is not int or value != EXPECTED_UPDATES for value in apply_counts.values()):
        raise ValueError("Task98 SFT underlying optimizer.step count is not 34 on every rank")
    if receipt.get("real_action_examples") != EXPECTED_REAL_EXAMPLES:
        raise ValueError("Task98 SFT receipt has an incorrect real Action example count")
    if receipt.get("unique_rollouts") != EXPECTED_ROLLOUTS or receipt.get("task_coverage") != 10:
        raise ValueError("Task98 SFT receipt has incorrect rollout/task coverage")
    if receipt.get("action_tokens") != EXPECTED_ACTION_TOKENS or receipt.get("padding_rows") != EXPECTED_PADDING_ROWS:
        raise ValueError("Task98 SFT receipt has incorrect Action-token or padding counts")
    source_commit = receipt.get("source_commit_sha")
    if not isinstance(source_commit, str) or len(source_commit) != 40 or any(c not in "0123456789abcdef" for c in source_commit):
        raise ValueError("Task98 SFT receipt must identify the full source commit")
    claim_id = receipt.get("claim_id")
    if not isinstance(claim_id, str) or not claim_id.strip():
        raise ValueError("Task98 SFT receipt must identify its one-shot claim")
    for key in ("training_claim_sha256", "run_started_sha256"):
        value = receipt.get(key)
        if not isinstance(value, str) or len(value) != 64 or any(c not in "0123456789abcdef" for c in value):
            raise ValueError(f"Task98 SFT receipt has an invalid {key}")
    return normalized


def make_training_arguments(config: Mapping[str, Any], output_dir: Path) -> Any:
    """Translate the frozen JSON science config into production HF arguments."""
    from transformers import TrainingArguments

    fsdp = config.get("fsdp")
    if not isinstance(fsdp, Mapping):
        raise ValueError("Task98 frozen config lacks FSDP settings")
    return TrainingArguments(
        output_dir=str(output_dir),
        use_cpu=False,
        per_device_train_batch_size=int(config["per_device_batch_size"]),
        gradient_accumulation_steps=int(config["gradient_accumulation_steps"]),
        num_train_epochs=float(config["epochs"]),
        max_steps=-1,
        learning_rate=float(config["learning_rate"]),
        lr_scheduler_type=str(config["lr_scheduler_type"]),
        warmup_steps=int(config["warmup_steps"]),
        weight_decay=float(config["weight_decay"]),
        optim=str(config["optimizer"]),
        max_grad_norm=float(config["max_grad_norm"]),
        bf16=(config["precision"] == "bf16"),
        fsdp=str(fsdp["strategy"]),
        fsdp_config={
            "transformer_layer_cls_to_wrap": list(fsdp["transformer_layer_cls_to_wrap"]),
            "use_orig_params": bool(fsdp["use_orig_params"]),
            "activation_checkpointing": bool(fsdp["activation_checkpointing"]),
        },
        gradient_checkpointing=bool(config["gradient_checkpointing"]),
        ddp_find_unused_parameters=False,
        dataloader_drop_last=False,
        dataloader_num_workers=0,
        remove_unused_columns=False,
        save_strategy="no",
        logging_strategy="steps",
        logging_steps=1,
        report_to=[],
        seed=17,
        data_seed=17,
        disable_tqdm=True,
    )


def load_frozen_m0_with_lora(model_root: Path, config: Mapping[str, Any]) -> tuple[Any, Any]:
    """Load the already-verified M0 and apply the frozen LoRA adapter config."""
    import torch
    from peft import LoraConfig, TaskType, get_peft_model
    from transformers import AutoModelForCausalLM, AutoTokenizer

    model = AutoModelForCausalLM.from_pretrained(
        str(model_root), local_files_only=True, trust_remote_code=False,
        torch_dtype=torch.bfloat16,
    )
    model.config.use_cache = False
    lora = config["lora"]
    model = get_peft_model(model, LoraConfig(
        r=int(lora["r"]), lora_alpha=int(lora["alpha"]),
        lora_dropout=float(lora["dropout"]),
        target_modules=list(lora["target_modules"]), bias=str(lora["bias"]),
        task_type=TaskType.CAUSAL_LM,
    ))
    trainable = [(name, parameter) for name, parameter in model.named_parameters()
                 if parameter.requires_grad]
    if not trainable or any("lora_" not in name for name, _ in trainable):
        raise RuntimeError("Task98 SFT must train only LoRA parameters")
    tokenizer = AutoTokenizer.from_pretrained(
        str(model_root), local_files_only=True, trust_remote_code=False, use_fast=True)
    tokenizer.padding_side = "right"
    return model, tokenizer


def build_task98_trainer(*, model: Any, tokenizer: Any, dataset: Any,
                         training_args: Any, dist_module: Any | None = None,
                         base_trainer: type | None = None,
                         pre_forward_probe: Any | None = None) -> Any:
    """Build the actual Transformers Trainer subclass and frozen Action loss."""
    if base_trainer is None:
        from transformers import Trainer as base_trainer
    trainer_class = make_task98_trainer(
        base_trainer, dist_module=dist_module, pre_forward_probe=pre_forward_probe)
    collator = Task98ActionCollator(
        pad_token_id=(tokenizer.pad_token_id if tokenizer.pad_token_id is not None
                      else tokenizer.eos_token_id))
    return trainer_class(
        model=model, args=training_args, train_dataset=dataset,
        data_collator=collator, processing_class=tokenizer,
    )


def resolve_production_update_plan(trainer: Any) -> tuple[Any, dict[str, Any]]:
    """Resolve update count from the installed Trainer's actual sharded loader."""
    loader = trainer.get_train_dataloader()
    plan = make_resolved_training_plan(trainer, loader)
    observed = (plan["train_dataloader_steps"], plan["optimizer_updates_per_epoch"],
                plan["gradient_accumulation_steps"], plan["max_steps"])
    if observed != (EXPECTED_UPDATES, EXPECTED_UPDATES, 1, EXPECTED_UPDATES):
        raise RuntimeError(f"Task98 production Trainer did not resolve the frozen 34-update plan: {plan}")
    return loader, plan


def _runtime_identity(trainer: Any) -> dict[str, Any]:
    import accelerate
    import peft
    import torch
    import transformers
    import transformers.trainer as trainer_module

    trainer_path = Path(trainer_module.__file__).resolve(strict=True)
    return {
        "python": sys.version.split()[0],
        "torch": torch.__version__,
        "transformers": transformers.__version__,
        "peft": peft.__version__,
        "accelerate": accelerate.__version__,
        "trainer_class": f"{type(trainer).__module__}.{type(trainer).__qualname__}",
        "trainer_module_path": str(trainer_path),
        "trainer_module_sha256": sha256_file(trainer_path),
        "task98_sft_runtime_sha256": sha256_file(Path(__file__).resolve()),
    }


def _tensor_digest(model: Any, torch: Any) -> dict[str, Any]:
    digest = hashlib.sha256()
    count = elements = 0
    for name, parameter in sorted(model.named_parameters(), key=lambda item: item[0]):
        if not parameter.requires_grad:
            continue
        value = parameter.detach().to(device="cpu").contiguous()
        payload = (value.view(torch.uint16).numpy().tobytes()
                   if value.dtype == torch.bfloat16 else value.numpy().tobytes())
        digest.update(name.encode("utf-8") + b"\0")
        digest.update(str(value.dtype).encode("ascii") + b"\0")
        digest.update(payload)
        count += 1
        elements += value.numel()
    return {"sha256": digest.hexdigest(), "tensor_count": count, "elements": elements}


def _make_optimizer_apply_audit(trainer: Any) -> Any:
    """Attach the post-step hook after HF creates the optimizer."""
    from transformers import TrainerCallback

    class OptimizerApplyAudit(TrainerCallback):
        def __init__(self) -> None:
            self.count = 0
            self.handle = None

        def on_train_begin(self, args: Any, state: Any, control: Any, **kwargs: Any):
            optimizer = trainer.optimizer
            hook_target = getattr(optimizer, "optimizer", optimizer)
            register = getattr(hook_target, "register_step_post_hook", None)
            if not callable(register):
                raise RuntimeError(
                    "Task98 cannot independently observe actual optimizer.step applies")

            def applied_step(_optimizer: Any, _args: Any, _kwargs: Any) -> None:
                self.count += 1

            self.handle = register(applied_step)
            return control

    return OptimizerApplyAudit()


def _append_resolved_plan_event(root: Path, *, contract_profile: str,
                                plan: Mapping[str, Any], bindings: Mapping[str, Any],
                                claim_sha256: str | None = None) -> None:
    """Write the Trainer plan only to the ledger owned by its claim contract."""
    if contract_profile == "sft_only_v1":
        if not claim_sha256 or not SHA256_RE.fullmatch(claim_sha256):
            raise ValueError("SFT-only Trainer plan event requires the exact SFT-only claim SHA")
        ledger_name = SFT_ONLY_EVENTS_NAME
        event_name = "sft_only_trainer_resolved_plan"
        payload = {"claim_sha256": claim_sha256}
    elif contract_profile == "atomic_v1":
        ledger_name = EVENTS_NAME
        event_name = "trainer_resolved_plan"
        payload = {}
    else:
        raise ValueError("Unknown Task98 SFT event contract profile")
    append_jsonl_fsync(Path(root) / ledger_name, {
        "event": event_name,
        "plan": dict(plan),
        "task98_sft_config_sha256": bindings["task98_sft_config_sha256"],
        "task98_sft_executor_sha256": bindings["task98_sft_executor_sha256"],
        **payload,
    })


def _save_sft_artifact_and_receipt(
    *, trainer: Any, tokenizer: Any, run_root: Path,
    plan_record: Mapping[str, Any], claim_info: Mapping[str, Any],
    runtime: Mapping[str, Any], parameter_before: Mapping[str, Any],
    optimizer_counts: Mapping[str, int], metrics: Mapping[str, Any],
    elapsed_seconds: float, contract_profile: str = "atomic_v1",
    sft_only_binding: Mapping[str, Any] | None = None,
) -> dict[str, Any]:
    from task98_provenance import artifact_tree_identity

    adapter_root = run_root / ADAPTER_DIRNAME
    if adapter_root.exists() or adapter_root.is_symlink():
        raise FileExistsError("Task98 adapter output already exists; no overwrite/retry")
    trainer.save_model(str(adapter_root))
    if int(os.environ["RANK"]) == 0:
        tokenizer.save_pretrained(adapter_root)
        identity = artifact_tree_identity(adapter_root)
        trainable_after = _tensor_digest(trainer.model, __import__("torch"))
        if trainable_after["sha256"] == parameter_before["sha256"]:
            raise RuntimeError("Task98 SFT produced no LoRA parameter change")
        config = json.loads(Path(plan_record["paths"]["task98_sft_config"]).read_text(encoding="utf-8"))
        if contract_profile not in {"atomic_v1", "sft_only_v1"}:
            raise ValueError("Unknown Task98 SFT receipt contract profile")
        is_sft_only = contract_profile == "sft_only_v1"
        receipt = {
            "schema": ("TASK98_SFT_ONLY_COMPLETION_V1" if is_sft_only
                       else "task98_sft_receipt_v1"),
            "status": SFT_ONLY_STATUS if is_sft_only else SFT_STATUS,
            "claim_id": claim_info["claim_id"],
            "source_commit_sha": claim_info["source_commit_sha"],
            "sft_executor_sha256": plan_record["bindings"]["task98_sft_executor_sha256"],
            "base_model_tree_sha256": M0_TREE_SHA256,
            "base_model_receipt_sha256": M0_RECEIPT_SHA256,
            "base_model_config_sha256": M0_CONFIG_SHA256,
            "base_model_root": plan_record["paths"]["m0_root"],
            "dataset_sha256": DATASET_SHA256,
            "data_manifest_sha256": MANIFEST_SHA256,
            "dataset_path": plan_record["paths"]["dataset"],
            "real_action_examples": EXPECTED_REAL_EXAMPLES,
            "unique_rollouts": EXPECTED_ROLLOUTS,
            "task_coverage": 10,
            "action_tokens": EXPECTED_ACTION_TOKENS,
            "padding_rows": EXPECTED_PADDING_ROWS,
            "seed": 17,
            "world_size": EXPECTED_WORLD_SIZE,
            "epochs": 1,
            "per_device_batch_size": 1,
            "gradient_accumulation_steps": 1,
            "optimizer": config["optimizer"],
            "learning_rate": config["learning_rate"],
            "lora": config["lora"],
            "optimizer_updates": EXPECTED_UPDATES,
            "trainer_global_step": int(trainer.state.global_step),
            "optimizer_update_source": "installed_Transformers_Trainer_resolution",
            "resolved_trainer_plan": dict(plan_record["resolved_trainer_plan"]),
            "optimizer_apply_counts_by_rank": dict(optimizer_counts),
            "parameters_before_train": dict(parameter_before),
            "parameters_after_train": trainable_after,
            "adapter_root": str(adapter_root.resolve(strict=True)),
            "adapter_tree_hash_algorithm": identity["algorithm"],
            "adapter_tree_sha256": identity["tree_sha256"],
            "adapter_files": identity["files"],
            "adapter_bytes": identity["bytes"],
            "checkpoint_policy": {
                "intermediate_checkpoints": False,
                "resume": False,
                "final_artifact": "LoRA adapter tree identified by adapter_tree_sha256",
            },
            "training_metrics": {key: value for key, value in metrics.items()
                                 if isinstance(value, (str, int, float, bool, type(None)))},
            "runtime": dict(runtime),
            ("sft_only_claim_sha256" if is_sft_only else "training_claim_sha256"):
                claim_info["claim_sha256"],
            "run_started_sha256": plan_record["run_started_sha256"],
            "elapsed_seconds": float(elapsed_seconds),
            "model_loads": EXPECTED_WORLD_SIZE,
            "generation_requests": 0,
            "merge": 0,
            "evaluation": 0,
        }
        if is_sft_only:
            if sft_only_binding is None:
                raise ValueError("SFT-only completion must carry its exact claim binding")
            from task98_sft_only_claim import (
                SFT_ONLY_AUTHORIZED_STAGES, validate_sft_only_completion_receipt,
            )
            receipt.update({
                "authorized_stages": list(SFT_ONLY_AUTHORIZED_STAGES),
                "model_role": "TASK98_SFT_LORA_ADAPTER",
                "binding": dict(sft_only_binding),
                "task98_sft_config_sha256": plan_record["bindings"]["task98_sft_config_sha256"],
                "grpo": 0,
                "rank_training_updates": [
                    {"rank": rank, "optimizer_step_applies": int(optimizer_counts[str(rank)]),
                     "trainer_global_step": int(trainer.state.global_step)}
                    for rank in range(EXPECTED_WORLD_SIZE)
                ],
            })
            validate_sft_only_completion_receipt(
                receipt, expected_binding=sft_only_binding,
                claim_sha256=str(claim_info["claim_sha256"]),
                run_started_sha256=str(plan_record["run_started_sha256"]),
            )
            receipt_path = run_root / SFT_ONLY_RECEIPT_NAME
            events_path = run_root / SFT_ONLY_EVENTS_NAME
            completed_event = "sft_only_complete"
            completed_status = SFT_ONLY_STATUS
        else:
            validate_sft_completion_receipt(
                receipt, task98_sft_config_sha256=plan_record["bindings"]["task98_sft_config_sha256"])
            receipt_path = run_root / SFT_RECEIPT_NAME
            events_path = run_root / EVENTS_NAME
            completed_event = "sft_complete"
            completed_status = SFT_STATUS
        receipt_sha = write_json_exclusive(receipt_path, receipt)
        append_jsonl_fsync(events_path, {
            "event": completed_event, "receipt_sha256": receipt_sha,
            "optimizer_updates": EXPECTED_UPDATES,
            "adapter_tree_sha256": identity["tree_sha256"],
            **({"claim_sha256": claim_info["claim_sha256"]} if is_sft_only else {}),
        })
        if is_sft_only:
            validate_sft_only_completion_receipt(
                receipt, expected_binding=sft_only_binding,
                claim_sha256=str(claim_info["claim_sha256"]),
                run_started_sha256=str(plan_record["run_started_sha256"]),
                receipt_path=receipt_path,
            )
        return {"status": completed_status, "receipt_path": str(receipt_path),
                "receipt_sha256": receipt_sha,
                "adapter_tree_sha256": identity["tree_sha256"]}
    return {"status": "TASK98_SFT_SAVED_NONZERO_RANK", "rank": int(os.environ["RANK"])}


def _initialize_task98_process_group(torch: Any, dist: Any, *, rank: int,
                                    local_rank: int, world: int,
                                    expected_world_size: int = EXPECTED_WORLD_SIZE) -> str:
    """Initialize the torchrun default group once, after claim validation.

    Task98's worker is the sole owner: torchrun supplies rendezvous/rank
    environment variables, while Transformers/Accelerate consume the group
    created here. An unexpected preinitialized group is rejected rather than
    silently reused or initialized twice.
    """
    if not dist.is_available():
        raise RuntimeError("Task98 requires an available torch.distributed backend")
    if dist.is_initialized():
        raise RuntimeError("Task98 worker owns process-group initialization; group was already initialized")
    if (world != expected_world_size or not 0 <= rank < world
            or not 0 <= local_rank < expected_world_size):
        raise RuntimeError("Task98 process-group rank environment differs from the frozen world")

    if torch.cuda.is_available():
        device_count = torch.cuda.device_count()
        if device_count < expected_world_size or local_rank >= device_count:
            raise RuntimeError("Task98 LOCAL_RANK has no corresponding visible CUDA device")
        # Bind this process to its torchrun-local GPU before NCCL initialization.
        torch.cuda.set_device(local_rank)
        backend = "nccl"
    else:
        # Used only for CPU/Gloo integration tests. Production worker below
        # fails closed before model loading unless the backend is NCCL.
        backend = "gloo"

    try:
        dist.init_process_group(
            backend=backend, init_method="env://", rank=rank, world_size=world,
        )
        if (not dist.is_initialized() or dist.get_rank() != rank
                or dist.get_world_size() != world):
            raise RuntimeError("Task98 initialized process-group identity differs from torchrun")
    except BaseException:
        if dist.is_initialized():
            dist.destroy_process_group()
        raise
    return backend


def _destroy_task98_process_group(dist: Any, *, owns: bool) -> None:
    """Destroy only the default process group initialized by this worker."""
    if owns and dist.is_initialized():
        dist.destroy_process_group()


def _run_sft_worker_after_group_init(paths: SFTPaths, *, torch: Any, dist: Any,
                                     rank: int, world: int, root: Path,
                                     start_name: str,
                                     contract_profile: str, record: Mapping[str, Any],
                                     claim_info: Mapping[str, Any],
                                     sft_only_binding: Mapping[str, Any] | None) -> dict[str, Any]:
    """Run Trainer work with a validated, worker-owned process group."""
    model, tokenizer = load_frozen_m0_with_lora(
        Path(record["paths"]["m0_root"]),
        validate_task98_sft_config(paths.task98_sft_config)["config"],
    )
    args = make_training_arguments(
        validate_task98_sft_config(paths.task98_sft_config)["config"],
        root / "trainer_state",
    )
    pre_forward_probe = None
    if contract_profile == "sft_only_v1":
        from task114_fsdp_v1 import make_pre_forward_probe
        pre_forward_probe = make_pre_forward_probe(
            run_root=root, rank=rank, world_size=world,
        )
    trainer = build_task98_trainer(
        model=model, tokenizer=tokenizer, dataset=record["_dataset_object"],
        training_args=args, dist_module=dist,
        pre_forward_probe=pre_forward_probe,
    )
    _, resolved = resolve_production_update_plan(trainer)
    if rank == 0:
        _append_resolved_plan_event(
            root, contract_profile=contract_profile, plan=resolved,
            bindings=record["bindings"],
            claim_sha256=(claim_info["claim_sha256"]
                          if contract_profile == "sft_only_v1" else None),
        )
    runtime = _runtime_identity(trainer)
    parameter_before = _tensor_digest(model, torch)
    optimizer_audit = _make_optimizer_apply_audit(trainer)
    trainer.add_callback(optimizer_audit)
    started_at = time.monotonic()
    result = trainer.train(resume_from_checkpoint=False)
    elapsed = time.monotonic() - started_at
    if optimizer_audit.handle is None:
        raise RuntimeError("Task98 optimizer-step audit hook did not attach")
    optimizer_audit.handle.remove()
    if int(trainer.state.global_step) != EXPECTED_UPDATES:
        raise RuntimeError("Task98 SFT worker did not finish exactly 34 Trainer global steps")
    gathered: list[Any] = [None] * EXPECTED_WORLD_SIZE
    dist.all_gather_object(gathered, {"rank": rank, "applied_steps": optimizer_audit.count})
    counts = {str(row["rank"]): int(row["applied_steps"]) for row in gathered}
    if set(counts) != {str(i) for i in range(EXPECTED_WORLD_SIZE)} or any(
            value != EXPECTED_UPDATES for value in counts.values()):
        raise RuntimeError("Task98 SFT underlying optimizer.step counts differ from 34 on eight ranks")
    record_for_save = {
        **record,
        "run_started_sha256": sha256_file(root / start_name),
        "resolved_trainer_plan": resolved,
    }
    dist.barrier()
    output = _save_sft_artifact_and_receipt(
        trainer=trainer, tokenizer=tokenizer, run_root=root,
        plan_record=record_for_save, claim_info=claim_info, runtime=runtime,
        parameter_before=parameter_before, optimizer_counts=counts,
        metrics=getattr(result, "metrics", {}), elapsed_seconds=elapsed,
        contract_profile=contract_profile, sft_only_binding=sft_only_binding,
    )
    dist.barrier()
    return {**output, "rank": rank, "world_size": world,
            "trainer_global_step": EXPECTED_UPDATES, "elapsed_seconds": elapsed}


def execute_sft_worker(paths: SFTPaths, *, sft_only_context: Mapping[str, Any] | None = None) -> dict[str, Any]:
    """One torchrun worker; requires an externally-created stage-specific claim.

    The Task98 control plane still hard-disables dispatch. This function is
    not dispatched by Task110 preflight and is never called against a production
    model except through its externally authorized claim-gated launcher.
    """
    rank = int(os.environ.get("RANK", "-1"))
    local_rank = int(os.environ.get("LOCAL_RANK", "-1"))
    world = int(os.environ.get("WORLD_SIZE", "0"))
    if world != EXPECTED_WORLD_SIZE or not 0 <= rank < world or not 0 <= local_rank < world:
        raise RuntimeError("Task98 SFT worker requires the frozen eight-rank torchrun world")
    root = Path(paths.run_root)
    reject_symlink_components(root, "Task98 SFT run root")
    if not root.is_dir() or (root.stat().st_mode & 0o077):
        raise ValueError("Task98 SFT worker requires the separately initialized real run root")
    if sft_only_context is None:
        contract_profile = "atomic_v1"
        start_name = RUN_STARTED_NAME
        start_status = "TASK98_RUN_STARTED"
        events_name = EVENTS_NAME
        receipt_name = SFT_RECEIPT_NAME
        started = read_json(root / start_name, "Task98 run-start receipt")
        if started.get("status") != start_status:
            raise ValueError("Task98 SFT worker has no valid run-start receipt")
        record = validate_sft_inputs(paths, require_claim_absent=False,
                                     require_run_root_absent=False)
        claim_info = validate_training_claim(paths.claim_path, run_root=root,
                                             expected_binding=record["bindings"])
        if (started.get("claim_sha256") != claim_info["claim_sha256"]
                or started.get("claim_id") != claim_info["claim_id"]
                or started.get("bindings") != record["bindings"]
                or started.get("source_commit_sha") != claim_info["source_commit_sha"]):
            raise ValueError("Task98 run-start receipt is not bound to the consumed atomic claim")
        sft_only_binding = None
    else:
        from task98_sft_only_claim import (
            build_sft_only_binding, validate_sft_only_claim,
        )
        if sft_only_context.get("contract") != "TASK98_SFT_ONLY_CLAIM_V1":
            raise ValueError("Task98 SFT-only worker contract discriminator mismatch")
        contract_profile = "sft_only_v1"
        start_name = SFT_ONLY_RUN_STARTED_NAME
        start_status = "SFT_ONLY_ATTEMPT_STARTED"
        events_name = SFT_ONLY_EVENTS_NAME
        receipt_name = SFT_ONLY_RECEIPT_NAME
        started = read_json(root / start_name, "Task98 SFT-only run-start receipt")
        if started.get("status") != start_status:
            raise ValueError("Task98 SFT-only worker has no valid attempt-start receipt")
        record = validate_sft_inputs(
            paths, require_claim_absent=False, require_run_root_absent=False,
            require_merge_stage_config=False,
        )
        sft_only_binding = build_sft_only_binding(
            repo_root=Path(sft_only_context["repo_root"]),
            input_bindings=record["bindings"],
            dependency_manifest=Path(sft_only_context["dependency_manifest"]),
            run_root=root,
        )
        claim_info = validate_sft_only_claim(
            paths.claim_path, run_root=root, expected_binding=sft_only_binding,
            allow_consumed=True,
        )
        if (started.get("claim_sha256") != claim_info["claim_sha256"]
                or started.get("consumed_marker_sha256")
                != sha256_file(Path(claim_info["consumed_marker_path"]))
                or started.get("claim_id") != claim_info["claim_id"]
                or started.get("binding") != sft_only_binding
                or started.get("source_commit_sha") != claim_info["source_commit_sha"]):
            raise ValueError("Task98 SFT-only start receipt is not bound to the exact claim and runtime")
        from task114_fsdp_v1 import verify_active_runtime
        verify_active_runtime()
    for name in (ADAPTER_DIRNAME, receipt_name, events_name):
        target = root / name
        if target.exists() or target.is_symlink():
            raise FileExistsError(f"Task98 SFT output already exists; no resume/retry: {name}")

    import torch
    import torch.distributed as dist

    backend = _initialize_task98_process_group(
        torch, dist, rank=rank, local_rank=local_rank, world=world,
        expected_world_size=EXPECTED_WORLD_SIZE,
    )
    owns_process_group = True
    try:
        if backend != "nccl":
            raise RuntimeError("Task98 production SFT worker requires CUDA/NCCL; CPU/Gloo is test-only")
        if dist.get_world_size() != EXPECTED_WORLD_SIZE or dist.get_rank() != rank:
            raise RuntimeError("Task98 worker initialized process group with the wrong rank/world")
        return _run_sft_worker_after_group_init(
            paths, torch=torch, dist=dist, rank=rank, world=world, root=root,
            start_name=start_name,
            contract_profile=contract_profile, record=record,
            claim_info=claim_info, sft_only_binding=sft_only_binding,
        )
    finally:
        _destroy_task98_process_group(dist, owns=owns_process_group)


def execute_sft_only_worker(paths: SFTPaths, *, repo_root: Path,
                            dependency_manifest: Path) -> dict[str, Any]:
    """One torchrun rank for TASK98_SFT_ONLY_CLAIM_V1; no merge or GRPO authority."""
    return execute_sft_worker(paths, sft_only_context={
        "contract": "TASK98_SFT_ONLY_CLAIM_V1",
        "repo_root": str(Path(repo_root).resolve(strict=True)),
        "dependency_manifest": str(Path(dependency_manifest).resolve(strict=True)),
    })
