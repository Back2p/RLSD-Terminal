#!/usr/bin/env python3
"""Resolve one frozen Task-14 SkyRL config without starting Ray or training."""

from __future__ import annotations

import argparse
import json
from pathlib import Path


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--config-dir", type=Path, required=True)
    parser.add_argument("--model", type=Path, required=True)
    parser.add_argument("--train-data", type=Path, required=True)
    parser.add_argument("--run-dir", type=Path, required=True)
    parser.add_argument("--provenance-path", type=Path, required=True)
    parser.add_argument(
        "--condition",
        choices=["baseline", "nll_turn", "hindsight", "hierarchical"],
        required=True,
    )
    parser.add_argument("--seed", type=int, required=True)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()

    import hydra
    from omegaconf import OmegaConf

    run_dir = args.run_dir.resolve()
    overrides = [
        f"data.train_data=[{args.train_data.resolve()}]",
        "data.val_data=[]",
        f"trainer.policy.model.path={args.model.resolve()}",
        "trainer.placement.colocate_all=false",
        "trainer.placement.colocate_policy_ref=true",
        "trainer.placement.policy_num_gpus_per_node=4",
        "trainer.placement.ref_num_gpus_per_node=4",
        "trainer.placement.critic_num_gpus_per_node=4",
        "trainer.placement.reward_num_gpus_per_node=4",
        "trainer.algorithm.advantage_estimator=grpo",
        "trainer.algorithm.use_kl_loss=false",
        "trainer.algorithm.use_kl_in_reward=false",
        "trainer.policy.fsdp_config.cpu_offload=true",
        # Engineering-only memory safeguard for the 8B FSDP2 backward pass.
        # It does not change the model, optimizer, rollout, reward, or credit
        # estimator and is shared by all three arms.
        "+trainer.policy.gradient_checkpointing=true",
        "trainer.gradient_checkpointing=true",
        "trainer.resume_mode=none",
        f"trainer.ckpt_path={run_dir / 'checkpoints'}",
        # Task 16 retains only the semantic HF final export.  The optimizer
        # checkpoint is not needed for this non-resumable five-update gate;
        # avoiding it keeps six final 8B exports within the YWJ disk budget.
        "trainer.max_ckpts_to_keep=0",
        "trainer.ckpt_interval=0",
        "trainer.hf_save_interval=5",
        f"trainer.export_path={run_dir / 'exports'}",
        "trainer.epochs=1",
        "trainer.update_epochs_per_batch=1",
        "trainer.train_batch_size=4",
        "trainer.policy_mini_batch_size=4",
        "trainer.micro_train_batch_size_per_gpu=1",
        "trainer.micro_forward_batch_size_per_gpu=1",
        "trainer.eval_batch_size=4",
        "trainer.eval_before_train=false",
        "trainer.eval_interval=-1",
        "trainer.max_prompt_length=2048",
        "trainer.logger=console",
        "trainer.project_name=turn_credit_pilot_v1",
        f"trainer.run_name=turn_credit_pilot_v1_{args.condition}_seed_{args.seed}",
        f"trainer.seed={args.seed}",
        "generator.model_dtype=bfloat16",
        "generator.run_engines_locally=true",
        "generator.num_inference_engines=1",
        "generator.inference_engine_tensor_parallel_size=2",
        "generator.n_samples_per_prompt=4",
        "generator.async_engine=true",
        "generator.batched=false",
        "generator.max_input_length=2048",
        "generator.max_turns=4",
        "generator.vllm_v1_disable_multiproc=true",
        "generator.enable_prefix_caching=false",
        "generator.enable_chunked_prefill=true",
        "generator.max_num_batched_tokens=1024",
        "generator.enforce_eager=true",
        "generator.gpu_memory_utilization=0.4",
        "generator.max_num_seqs=4",
        "generator.zero_reward_on_non_stop=false",
        "generator.sampling_params.max_generate_length=256",
        "generator.sampling_params.temperature=0.7",
        "generator.sampling_params.top_p=0.95",
        "generator.sampling_params.min_p=0.0",
        "generator.sampling_params.top_k=-1",
        '+generator.sampling_params.stop=["</command>"]',
        "+generator.sampling_params.include_stop_str_in_output=true",
        f"+turn_credit.condition={args.condition}",
        f"+trainer.turn_credit.provenance_path={args.provenance_path.resolve()}",
        f"trainer.terminal_rlsd.enabled={'true' if args.condition == 'hierarchical' else 'false'}",
        "trainer.terminal_rlsd.lambda=0.5",
        "trainer.terminal_rlsd.reweight_clip_range=0.2",
        "trainer.terminal_rlsd.oracle_required=true",
        f"+trainer.terminal_rlsd.evidence_dir={run_dir / 'metrics' / 'terminal_rlsd_evidence'}",
    ]

    with hydra.initialize_config_dir(version_base=None, config_dir=str(args.config_dir.resolve())):
        cfg = hydra.compose(config_name="ppo_base_config", overrides=overrides)
    resolved = OmegaConf.to_container(cfg, resolve=True)
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(resolved, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    print(json.dumps({"condition": args.condition, "seed": args.seed, "output": str(args.output.resolve())}, sort_keys=True))


if __name__ == "__main__":
    main()
