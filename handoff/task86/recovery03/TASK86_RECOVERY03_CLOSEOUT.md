# Task86 Recovery-03 SFT and M2 closeout

Date: 2026-10-18 (Asia/Shanghai)

## Result

Recovery-03 completed the single authorized Terminal SFT replacement run. This is a training artifact result, not yet an evaluation result or a claim of improved task success.

| Item | Evidence |
|---|---|
| Host / interpreter | `lh4090-node031`; `/mnt/data/ywj/rlsd_terminal_runtime08/venv/bin/python`, Python 3.12.14 |
| Isolated Transformers overlay | Transformers 4.53.0 FSDP-v1 one-line overlay; installed shared environment unchanged |
| One-shot claim | `/mnt/data/ywj/task86_sft_grpo_20261018/status/TASK86_SFT_RECOVERY03_CLAIM.json`; SHA256 `271676e8a4ceda6a34b1e52a9bc092919325c2b9a61a00554124ebd774c438b8` |
| Run root | `/mnt/data/ywj/task86_sft_grpo_20261018/runs/sft_terminal_action_lora_seed17_recovery03` |
| SFT updates / examples | 17/17 global optimizer updates; 135 supervised action examples plus one zero-weight pad row |
| Train runtime / loss | 60.9903 s; final logged train loss 0.0798139 |
| SFT adapter | SHA256 `86c321bd9efea2cb42517117ad3c3b5c4e0a686504e800c15c9112a013cd611f`; 30,709,192 bytes |
| SFT receipt | SHA256 `7769a88fcce5322be6014b6e2dfa5508f9ad11c461d751a6752fa8435fc96aa9`; status `TASK86_SFT_ADAPTER_COMPLETE` |
| Model activity | Eight model loads; 136 training forward microbatches; generation/evaluation 0; no intermediate checkpoint |

## M2 promotion

The SFT adapter was merged once on CPU into the exact Task83 merged-SFT initialization M0. The merge receipt is `/mnt/data/ywj/task86_sft_grpo_20261018/status/TASK86_M2_RECOVERY03_MERGE_RECEIPT.json`, SHA256 `1d1a28292a736f9fde768de9128af2d6a0cfee236e9aa68033353c7376270e00`.

M2 path: `/mnt/data/ywj/task86_sft_grpo_20261018/models/m2_terminal_sft_recovery03`.

- 14 model/tokenizer files, total 16,397,433,728 bytes.
- Inventory SHA256 `2e27af6f7052456061d120b645ce739d69bbc70b14e247fc8cdcae9efd1d11a6` (the exact newline-delimited path/size/SHA format used by the merge receipt; current per-file rows are checked against that receipt).
- All 14 files independently rehashed against the merge receipt; CPU-only `AutoModelForCausalLM.from_pretrained` loadability passed (`Qwen3ForCausalLM`, embedding `[151936, 4096]`). CUDA was not initialized; no forward, generation, optimizer, or evaluation occurred during this check.
- M2 differs from M0 bytes; M2 tokenizer vocabulary and special tokens match M0.

## Recovery boundary

Attempt-01 and Replacement-02 remain permanently sealed and untouched. Recovery-03 consumed exactly one fresh SFT claim; no retry or resume occurred. No Task85 claim was used. The prior Task86 model-free data split remains: 10 fitting tasks and 10 heldout-for-this-run tasks, disjoint by task ID. Results on those tasks, if subsequently measured, are preliminary and in-pool rather than external-generalization evidence.

## Next Task86 stage

Proceed only under the already-published Task86 Issue #1 authorization: construct the frozen 5-update/80-rollout GRPO schedule from the 10 train IDs only, initialize both policy and KL reference from this M2, retain the Task83 GRPO optimizer/loss/KL/seed17/H8/TP4/SP2/sampling profile, and use unique run/output paths. Then evaluate M0/M2/M3 on the same 10 heldout task IDs and frozen 40-slot manifest, with no endpoint data entering training. Do not mix Task85 or reuse any earlier claim.

## Source history

Recovery-03 implementation and preflight commits are on `codex/task86-recovery03-fsdp-fix-20261018`. The pinned Trainer issue is classified as a probable engineering root cause, not proven from the unavailable complete rank-5 traceback.
