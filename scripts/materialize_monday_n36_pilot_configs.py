#!/usr/bin/env python3
"""Resolve all four matched SkyRL configs for one Monday pilot phase.

The output configs are audit artifacts and are consumed with
``turn_credit_pilot_train.py --resolved-config``.  This script never loads a
model, starts Ray, or contacts a model server.
"""

from __future__ import annotations

import argparse
import copy
import hashlib
import json
from pathlib import Path
from typing import Any


METHODS = {
    "GRPO": ("grpo", False),
    "PURE_RLSD": ("pure_rlsd", True),
    "HINDSIGHT": ("hindsight", False),
    "HINDSIGHT_RLSD": ("hierarchical", True),
}
MODEL = Path("/mnt/data/ywj/seta_reproduction_20260826/models/Qwen3-8B")
H8_INPUT = 36608
H8_GENERATION = 4096
STAGE_B1_RUNTIME_OVERRIDES = (
    "trainer.policy.sequence_parallel_size=2",
    "trainer.sequence_parallel_backend=ulysses",
    "trainer.policy.fsdp_config.cpu_offload=true",
    "trainer.policy.fsdp_config.reshard_after_forward=true",
    "+trainer.policy.gradient_checkpointing=true",
    "trainer.gradient_checkpointing=true",
)


def canonical_sha(value: Any) -> str:
    raw = json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=False).encode()
    return hashlib.sha256(raw).hexdigest()


def require_new(path: Path) -> None:
    if path.exists():
        raise FileExistsError(f"refusing to overwrite existing config artifact: {path}")


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--phase", choices=("gate", "seed17"), required=True)
    parser.add_argument("--config-dir", type=Path, required=True)
    parser.add_argument("--train-data", type=Path, required=True)
    parser.add_argument("--provenance", type=Path, required=True)
    parser.add_argument("--run-root", type=Path, required=True)
    parser.add_argument("--output-dir", type=Path, required=True)
    parser.add_argument("--model", type=Path, default=MODEL)
    parser.add_argument("--seed", type=int, default=17)
    args = parser.parse_args()

    if args.model.resolve() != MODEL:
        raise ValueError(f"Monday pilot model is frozen to {MODEL}")
    if args.seed != 17:
        raise ValueError("Monday primary gate/pilot seed must remain 17")
    for path in (args.train_data, args.provenance):
        if not path.is_file():
            raise FileNotFoundError(path)
    if args.output_dir.exists():
        raise FileExistsError(f"refusing to overwrite config directory: {args.output_dir}")

    import hydra
    from omegaconf import OmegaConf

    phase_updates = 1 if args.phase == "gate" else 9
    save_final = args.phase == "seed17"
    checkpoint_interval = -1 if args.phase == "gate" else 1
    config_rows: list[dict[str, Any]] = []
    normalized_configs: list[dict[str, Any]] = []
    serialized_configs: list[tuple[Path, str]] = []

    for method, (condition, token_credit) in METHODS.items():
        run_dir = (args.run_root / args.phase / method.lower()).resolve()
        overrides = [
            *STAGE_B1_RUNTIME_OVERRIDES,
            f"data.train_data=[{args.train_data.resolve()}]",
            "data.val_data=[]",
            f"trainer.policy.model.path={args.model.resolve()}",
            "trainer.placement.colocate_all=false",
            "trainer.placement.colocate_policy_ref=true",
            "trainer.placement.policy_num_gpus_per_node=4",
            "trainer.placement.ref_num_gpus_per_node=4",
            "trainer.placement.critic_num_gpus_per_node=4",
            "trainer.placement.reward_num_gpus_per_node=4",
            "trainer.resume_mode=none",
            "trainer.epochs=1",
            "trainer.update_epochs_per_batch=1",
            "trainer.train_batch_size=4",
            "trainer.policy_mini_batch_size=4",
            "trainer.micro_train_batch_size_per_gpu=1",
            "trainer.micro_forward_batch_size_per_gpu=1",
            "trainer.eval_batch_size=4",
            "trainer.eval_before_train=false",
            "trainer.eval_interval=-1",
            f"trainer.max_prompt_length={H8_INPUT}",
            "trainer.logger=console",
            "trainer.project_name=formal_v23_monday_n36_preliminary_pilot",
            f"trainer.run_name=formal_v23_monday_{args.phase}_{method.lower()}_seed17",
            "trainer.seed=17",
            f"trainer.ckpt_path={run_dir / 'checkpoints'}",
            f"trainer.ckpt_interval={checkpoint_interval}",
            "trainer.max_ckpts_to_keep=1",
            "trainer.hf_save_interval=-1",
            f"trainer.export_path={run_dir / 'exports'}",
            "generator.backend=vllm",
            "generator.model_dtype=bfloat16",
            "generator.run_engines_locally=true",
            "generator.num_inference_engines=1",
            "generator.inference_engine_tensor_parallel_size=4",
            "generator.n_samples_per_prompt=4",
            "generator.async_engine=true",
            "generator.batched=false",
            f"generator.max_input_length={H8_INPUT}",
            "generator.max_turns=8",
            "generator.use_conversation_multi_turn=true",
            "generator.vllm_v1_disable_multiproc=true",
            "generator.enable_prefix_caching=false",
            "generator.enable_chunked_prefill=true",
            "generator.enforce_eager=true",
            "generator.max_num_batched_tokens=4096",
            "generator.max_num_seqs=4",
            "generator.gpu_memory_utilization=0.4",
            "generator.zero_reward_on_non_stop=false",
            f"generator.sampling_params.max_generate_length={H8_GENERATION}",
            "generator.sampling_params.temperature=0.7",
            "generator.sampling_params.top_p=0.95",
            "generator.sampling_params.min_p=0.0",
            "generator.sampling_params.top_k=-1",
            '+generator.sampling_params.stop=["</command>","</action>"]',
            "+generator.sampling_params.include_stop_str_in_output=true",
        ]
        with hydra.initialize_config_dir(version_base=None, config_dir=str(args.config_dir.resolve())):
            cfg = hydra.compose(config_name="ppo_base_config", overrides=overrides)
        OmegaConf.update(
            cfg,
            "turn_credit",
            {"condition": condition, "seed": 17},
            merge=True,
            force_add=True,
        )
        OmegaConf.update(
            cfg,
            "trainer.turn_credit",
            {
                "condition": condition,
                "provenance_path": str(args.provenance.resolve()),
                "accounting_path": str(run_dir / "metrics" / "accounting.jsonl"),
                "save_final_export": save_final,
            },
            merge=True,
            force_add=True,
        )
        OmegaConf.update(
            cfg,
            "trainer.terminal_rlsd.enabled",
            token_credit,
            force_add=True,
        )
        OmegaConf.update(cfg, "trainer.terminal_rlsd.lambda", 0.5, force_add=True)
        OmegaConf.update(cfg, "trainer.terminal_rlsd.reweight_clip_range", 0.2, force_add=True)
        OmegaConf.update(cfg, "trainer.terminal_rlsd.oracle_required", True, force_add=True)
        OmegaConf.update(
            cfg,
            "trainer.terminal_rlsd.evidence_dir",
            str(run_dir / "metrics" / "terminal_rlsd_evidence"),
            force_add=True,
        )
        resolved = OmegaConf.to_container(cfg, resolve=True)
        if not isinstance(resolved, dict):
            raise TypeError("resolved SkyRL configuration is not a mapping")

        output = args.output_dir / f"{method.lower()}.json"
        require_new(output)
        serialized_payload = json.dumps(resolved, indent=2, sort_keys=True) + "\n"
        serialized_configs.append((output, serialized_payload))
        normalized = copy.deepcopy(resolved)
        trainer = normalized["trainer"]
        trainer["run_name"] = "<RUN_NAME>"
        trainer["ckpt_path"] = "<RUN_ROOT>/checkpoints"
        trainer["export_path"] = "<RUN_ROOT>/exports"
        normalized["turn_credit"]["condition"] = "<METHOD>"
        trainer["turn_credit"]["accounting_path"] = "<RUN_ROOT>/metrics/accounting.jsonl"
        trainer["turn_credit"]["condition"] = "<METHOD>"
        trainer["terminal_rlsd"]["enabled"] = "<METHOD>"
        trainer["terminal_rlsd"]["evidence_dir"] = "<RUN_ROOT>/metrics/terminal_rlsd_evidence"
        normalized_configs.append(normalized)
        config_rows.append(
            {
                "method": method,
                "condition": condition,
                "config_path": str(output.resolve()),
                "config_file_sha256": hashlib.sha256(serialized_payload.encode("utf-8")).hexdigest(),
                "shared_config_sha256": canonical_sha(normalized),
                "optimizer_updates_expected": phase_updates,
                "trajectories_expected": 16 if args.phase == "gate" else 144,
                "model_path": str(args.model.resolve()),
                "rlsd_enabled": token_credit,
            }
        )

    shared_hashes = {row["shared_config_sha256"] for row in config_rows}
    if len(shared_hashes) != 1 or any(config != normalized_configs[0] for config in normalized_configs[1:]):
        raise RuntimeError("four method configs differ outside the method/condition/output fields")

    summary = {
        "schema_version": "formal_v23_monday_n36_resolved_configs_v1",
        "phase": args.phase,
        "seed": 17,
        "model_path": str(args.model.resolve()),
        "model_path_must_equal_frozen_qwen3_8b": True,
        "updates_per_method": phase_updates,
        "trajectories_per_method": 16 if args.phase == "gate" else 144,
        "optimizer_defaults_preserved_from_pinned_skyrl_base_config": True,
        "h8": {
            "max_turns": 8,
            "max_input_length": H8_INPUT,
            "max_generate_length_per_turn": H8_GENERATION,
            "temperature": 0.7,
            "top_p": 0.95,
            "min_p": 0.0,
            "top_k": -1,
            "stop": ["</command>", "</action>"],
            "include_stop_string": True,
            "thinking_mode": "current_thinking (Stage0A ModeAwareTokenizer)"
        },
        "base_optimizer_config": {
            "use_kl_loss": bool(normalized_configs[0]["trainer"]["algorithm"]["use_kl_loss"]),
            "use_kl_in_reward": bool(normalized_configs[0]["trainer"]["algorithm"]["use_kl_in_reward"]),
            "policy_learning_rate": float(normalized_configs[0]["trainer"]["policy"]["optimizer_config"]["lr"]),
            "policy_adam_betas": list(normalized_configs[0]["trainer"]["policy"]["optimizer_config"]["adam_betas"]),
            "policy_weight_decay": float(normalized_configs[0]["trainer"]["policy"]["optimizer_config"]["weight_decay"]),
            "policy_max_grad_norm": float(normalized_configs[0]["trainer"]["policy"]["optimizer_config"]["max_grad_norm"]),
        },
        "methods": config_rows,
        "counters_before_run": {
            "model_calls": 0,
            "optimizer_updates": 0,
            "critic_calls": 0,
            "teacher_forwards": 0,
            "blind_evaluation_trajectories": 0,
            "formal_evaluation_trajectories": 0,
        },
    }
    args.output_dir.mkdir(parents=True)
    for output, payload in serialized_configs:
        output.write_text(payload, encoding="utf-8")
    summary_path = args.output_dir / "config_manifest.json"
    require_new(summary_path)
    summary_path.write_text(json.dumps(summary, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    print(json.dumps({"phase": args.phase, "methods": len(config_rows), "shared_config_sha256": next(iter(shared_hashes)), "manifest": str(summary_path)}, sort_keys=True))


if __name__ == "__main__":
    main()
