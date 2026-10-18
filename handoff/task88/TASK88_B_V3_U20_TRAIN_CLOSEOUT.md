# Task88 B-v3 U20 training closeout

Date: 2026-10-18 (server time snapshots below are UTC)  
Status: TRAINING CLOSED; EXPORT ACCEPTANCE PASS; evaluation claim not yet created  
Scope: evidence closeout only. This does not create a training run or claim.

## Executive result

The single authorized B-v3 run returned normally. The frozen schedule and runtime accounting agree on 20 updates and 320 unique completed training rollouts. The 2,157 generation-request events are attempts, not 2,157 completed generations. No critic or teacher calls were recorded. The final-only export is structurally complete and CPU-loadable; tensor comparison confirms a nontrivial parameter difference from the frozen M0 initializer after both are cast to the evaluator's BF16 precision.

The fixed Task86 40-slot DEV evaluation has **not** run for B-v3. There is no B-v3 DEV score and no B-v3 evaluation claim in this closeout.

## Training identity and accounting

- Host: lh4090-node031.
- Run root: /mnt/data/ywj/task88_grpo_20261018/runs/task88_m0_direct_grpo_u20_v3
- Initializer: /mnt/data/ywj/task83_sft_cpu_audit_20261017/cpu_impl/status/sft_candidate1_qwen3_8b_merged_seed17
- Frozen M0 source-tree receipt hash: 54d03d8193142a59c7ca05cc15cf504d64bd64d52583ebb340871bb4675e43db (14 files; 16,397,432,912 bytes).
- B-v3 claim status: TASK88_ARM_B_V3_GRPO_CLAIM_CONSUMED; no retry/resume.
- Execution plan SHA256: 906c7f99fe3f90570a0cda8d7990b1598a046d62a3bf6fd44fb7844576d4c5d6.
- Claim SHA256: 02fa9a7010b10515cfd8d56124dd990de15d1e2ff41bf862ff7270680353ecc9.
- Claim binds M0 tree, 20 updates, 320 rollout slots, resolved config SHA256 134bdf92752f5f4a3686ef5bdc3d592a45e1a02f5e8948bdfdc682aa7bd91787, schedule SHA256 65641741d026ae57a44c90a35f64c9c309717b348a3f3f5c7a1e8d1057e3a47f, and training Parquet SHA256 661657c4b98a48261069aec09ce50e07ded8782a9565f58582ab2c5c3c35c18d.
- Runtime source used Python 3.12.14 and the frozen Task83/SkyRL source identities in the execution plan; B-v3 runner SHA256 c795aa62cd3c1264c2b89048ecd35f4b457eca25fc60f062e9c3c7517e43b690.
- Worker exit: TASK88_TRAINER_MAIN_RETURNED, terminal=true. The trainer log contains both “Training done!” and “Successfully saved model weights.”

Independent accounting checks:

| Evidence | Observed | Check |
|---|---:|---|
| Completed rollout batches | 20 | PASS |
| Optimizer global steps | 1 through 20 | PASS |
| policy_update_steps | 1.0 at every step | PASS |
| Completed reward rollouts | 320 | PASS |
| Distinct completed rollout IDs | 320/320 | PASS |
| Generation request attempts | 2,157 | Counted as attempts, not completions |
| Critic calls | 0 | PASS |
| Teacher forwards | 0 | PASS |
| Final semantic export events | 1 | PASS |
| Intermediate checkpoint/export | none observed; frozen config is final-only | PASS |

The 320 accounting completion identities match the 320 provenance rollout IDs. They also match the frozen B-v3 schedule slots by (logical update, task ID, sample index): 20 updates × 4 scheduled tasks × 4 samples, with no duplicate or missing slot. Each update contains 16 rollouts. Provenance records seed 17. The run reached a normal terminal worker return.

Training-only rewards, recomputed from completed rollout accounting (not DEV capability):

| Update | Mean raw reward | pass@4 |
|---:|---:|---:|
| 1 | 0.4375 | 0.75 |
| 2 | 0.6875 | 1.00 |
| 3 | 0.8125 | 1.00 |
| 4 | 0.5000 | 0.75 |
| 5 | 0.1875 | 0.50 |
| 6 | 0.5000 | 0.75 |
| 7 | 1.0000 | 1.00 |
| 8 | 0.8750 | 1.00 |
| 9 | 0.5000 | 0.50 |
| 10 | 0.3750 | 0.50 |
| 11 | 0.8125 | 1.00 |
| 12 | 0.8125 | 1.00 |
| 13 | 0.8750 | 1.00 |
| 14 | 0.5000 | 0.75 |
| 15 | 0.3125 | 0.75 |
| 16 | 0.9375 | 1.00 |
| 17 | 0.8125 | 1.00 |
| 18 | 0.9375 | 1.00 |
| 19 | 0.3750 | 0.75 |
| 20 | 0.6875 | 1.00 |

The finite trainer diagnostics include policy_kl range 0.0023317643–656.8202428 and raw_grad_norm range 0.0087989–1481.4990234; the largest values occur at U12. U20 policy_kl=1.3627068214 and raw_grad_norm=2.0850887299. These are preserved as diagnostics, not post-hoc stop criteria and not by themselves evidence of failure. Provenance marks all_advantages_zero=true at U7 and U9; this is an optimization-signal observation for later interpretation, not an endpoint result.

## U20 export identity, completeness, and loadability

Export path: /mnt/data/ywj/task88_grpo_20261018/runs/task88_m0_direct_grpo_u20_v3/exports/global_step_21/policy/

- Exact expected export set: 17 files, including exactly seven referenced safetensors shards; no missing or unexpected export files.
- Aggregate file bytes: 32,778,904,174.
- Model index: 399 tensor keys, seven shard names, metadata total_size 32,762,941,440 bytes.
- U20 receipt-tree SHA256 (sorted path/size/SHA JSON contract): 37bc85361862d8dea9a81df53d0b991ac958912a7fcecc5c6ddfda3935c0525c.
- U20 Task86 merged-tree SHA256 (Task86 evaluator newline inventory contract): b71b53739fcd86e24e1543f76e69666798866274bcc90b5e0a4cdf68dc70811a.
- Config SHA256: a0d9d1b1b79e5632791e524a1b0e0cab0f7c3e328feb598e02c1b112658350a8.
- Index SHA256: 222640211d1b3b55d5b5afede67c601ac70b25f8c1b65505619d66623d920877.
- Model family is Qwen3, vocab 151936, hidden size 4096, 36 layers. Stored weights are F32 from the FSDP export.
- M2/U20 config differences are limited to the expected metadata fields: architectures, pad_token_id, torch_dtype, use_cache. The raw U20 architecture label is FSDPQwen3ForCausalLM. The existing Task86 evaluator resolves native Qwen3 by an in-memory-only architectures override; no model/config bytes were changed.
- All seven tokenizer/chat-template assets are byte-identical to M0 and M2. The frozen evaluator’s exact ModeAwareTokenizer path rendered the 10 unique heldout task prompts identically for M0, M2, and U20, all within the 36,608-token context limit. The 40 historical M0/M2/M3 slot prompt hashes each match the frozen manifest and are identical across conditions. Historical artifacts store prompt hashes rather than the original prompt token arrays; equality of IDs is therefore verified by deterministic reconstruction through the frozen tokenizer/template, not by reading old token-ID arrays.
- CPU-only local_files_only AutoModelForCausalLM structural load succeeded under the pinned Python 3.12.14 / Torch 2.7.0 / Transformers 4.53.0 environment after applying the documented native-Qwen3 architecture normalization in memory. It resolved to Qwen3ForCausalLM with 8,190,735,360 parameters and no missing, unexpected, or mismatched keys. No forward, generation, optimizer, or CUDA initialization was performed.

M0/U20 weight comparison covers all 399 matching tensor keys and shapes. After casting both tensors to BF16—the frozen evaluator precision—510,370,055 of 8,190,735,360 elements differ across 334 tensors (about 6.23%). This excludes dtype-only F32-vs-BF16 representation changes and verifies a nontrivial learned-weight delta.

Per-file U20 export SHA256:

| File | Bytes | SHA256 |
|---|---:|---|
| added_tokens.json | 707 | c0284b582e14987fbd3d5a2cb2bd139084371ed9acbae488829a1c900833c680 |
| chat_template.jinja | 4,168 | a55ee1b1660128b7098723e0abcd92caa0788061051c62d51cbe87d9cf1974d8 |
| config.json | 1,574 | a0d9d1b1b79e5632791e524a1b0e0cab0f7c3e328feb598e02c1b112658350a8 |
| generation_config.json | 214 | 427565fe9c01ac08f4a0baaeb536322779193d8d28ba723831b49ed5ae778587 |
| merges.txt | 1,671,853 | 8831e4f1a044471340f7c0a83d7bd71306a5b867e95fd870f74d0c5308a904d5 |
| model-00001-of-00007.safetensors | 4,972,454,376 | 852765dd4efb8515093cb5be1ee3bcdf182286f0bd9bf511ee73d187fd5ede39 |
| model-00002-of-00007.safetensors | 4,832,048,608 | 08fb1e4d60e42db3ae5e48cfa04aecc5c984b0ed00a9ba820bc128119095e3f0 |
| model-00003-of-00007.safetensors | 4,832,048,656 | eb23c4b148b3e90004fe8bdff9295c0061babcc2009b5bdcb74240c4a36bc048 |
| model-00004-of-00007.safetensors | 4,999,855,528 | 11763ae860bb61f52df246117c4bdb590081000f91b0b62de10e50c94d39403a |
| model-00005-of-00007.safetensors | 4,832,048,672 | da261028e3e4ab8e0ed5596ebffbe1d5eccbf042abc30c46d16ac8fd4e8f8545 |
| model-00006-of-00007.safetensors | 4,832,048,672 | 94e6c74eca5e1cc19b52b7d35da5a542bea915921ef4a26ee0ed7c17a1d2bcca |
| model-00007-of-00007.safetensors | 3,462,482,728 | b9660f96583a88081ebf8ee3dacf4210cd6cf6ff66fe678c55b1312ac282e567 |
| model.safetensors.index.json | 32,914 | 222640211d1b3b55d5b5afede67c601ac70b25f8c1b65505619d66623d920877 |
| special_tokens_map.json | 613 | 76862e765266b85aa9459767e33cbaf13970f327a0e88d1c65846c2ddd3a1ecd |
| tokenizer.json | 11,422,654 | aeb13307a71acd8fe81861d94ad54ab689df773318809eed3cbe794b4492dae4 |
| tokenizer_config.json | 5,404 | 443bfa629eb16387a12ed1e277a2579c16d108e32f27484afa0e10b1440910 |
| vocab.json | 2,776,833 | ca10d7e9fb3ed18575dd1e277a2579c16d108e32f27484afa0e10b1440910 |

## Fixed Task86 DEV identity (for next stage)

- Frozen manifest: /mnt/data/ywj/task86_sft_grpo_20261018/manifests/task86_m0_m2_eval_manifest_v1.json
- Manifest SHA256: abe54595a3d746c5e8259169257c68f11931ad0896c3a236348651ea8d5f96d4
- 40 ordered entries; 10 heldout tasks × seeds 311/313 × slots 0/1.
- Existing M0/M2/M3 results are 20/40, 9/40, and 24/40 respectively. They remain in-pool DEV observations, not blind/generalization results.
- A read-only Task86 harness preflight revalidated 10/10 SIF hashes and 10/10 source trees, reconstructed the frozen 40-entry manifest byte-for-byte, and verified current M0/M2/U20 prompt token IDs on all 10 unique tasks. It used no model load, generation, optimizer, or endpoint call.
- The current host snapshot at 2026-10-18 15:09 UTC: all eight expected RTX 4090 UUIDs present; 0 MiB used on each; no GPU compute PIDs; one card reported 2% utilization with no compute PID. RAM available 527,690,399,744 bytes. /mnt/data/ywj free 846,213,492,736 bytes. The frozen Task86 evaluation reservation is 137,438,953,472 bytes with a 68,719,476,736-byte guard; both thresholds are met. No container was entered, stopped, or changed.
- Eval claim status: ABSENT as of this closeout. No B-v3 DEV model call has happened.

## Required interpretation

This closeout verifies training completion and export identity/loadability only. It does not establish B-v3 ability or improvement. U20 train reward/pass@4 are training diagnostics. The next authorized operation is one independent, one-shot B-v3 evaluation on the exact frozen Task86 40-slot in-pool DEV manifest, only after its own preclaim source/resource/output gates pass. If that evaluation fails after claim creation, preserve evidence and stop—no retry, resume, alternate manifest, or training.
