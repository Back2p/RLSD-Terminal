# Task86 Replacement-02 SFT Run Closeout

Status: `FAILED_AFTER_CLAIM / NO_RETRY / NO_ATTEMPT03`

This is an execution closeout, not an SFT result. The Replacement-02 one-shot was consumed. Per the GitHub authorization, the failed attempt is preserved and will not be resumed, retried, or followed by Attempt-03.

## Identity and authorization

- Authorization: GitHub Issue #1 comment `6237449554` (one fresh replacement SFT only).
- Source commit: `99add5af9ee78e539ef46de20970a0fc08e41b3b`.
- Replacement runner SHA256: `44c426fb3598878e8e294a0f7879971fb59b63f130b43624b16c1ef4ddac30bc`.
- Frozen SFT config SHA256: `e61655bab27d965cccdcf5d598c74008279948c711a782b5db72d5b748bc194b`.
- Authorization manifest SHA256: `a41c9c4fcc7dda971359d26fbcd9d03d812f13ebe69ffcc8b50f041c9cd4c3df`.
- Claim SHA256: `f2e6c17752847b7ea8bc6bba13fd7e7ffc25251a4f53f36f09f589901923b995` (`CLAIM_CONSUMED`).
- Preflight SHA256: `f61b5dedfe46467484c98b4369bab9d83eb56ee92b27d563f29b68d3300b8d7e`.
- Attempt-01 claim, preflight, and closeout SHA256 remained unchanged at their frozen values; the runner preflight checked all three before claim creation.

## Frozen inputs and batch contract

The preflight revalidated the 14-file M0 tree (`54d03d8193142a59c7ca05cc15cf504d64bd64d52583ebb340871bb4675e43db`), the 135-row SFT dataset (`11f52c2d62e69085d1c877e8e6313e45856e7fe99431b0cd0c7dc9149fae9563`), data manifest (`9e1c44d6820ef2279496c43b767577b2be5ad95b2e6359e2a5d0e9a12b75e3ab`), and split manifest (`b529ca5322cff1e7c7dfebf78075ab2a04cb4cc6e5efb953e5a7ec736d8a9b7e`). The frozen optimizer, LR, LoRA, epoch, task split, and sample content were unchanged.

All eight ranks wrote a durable `rank_batch_contract` event. Each recorded `trainer_world_size=8`, `runtime_world_size=8`, `per_device_train_batch_size=1`, `gradient_accumulation_steps=1`, and `effective_global_batch_size=8`; `trainer_train_batch_size_process_local=1` was recorded as an observation, not mistaken for the global batch. Rank IDs 0–7 were present. This resolves the prior assertion defect for this runtime.

## Execution outcome

- Host: `lh4090-node031`; Python `3.12.14`, Torch `2.7.0+cu128`, Transformers `4.53.0`, PEFT `0.15.2`, Accelerate `1.8.1`, Datasets `3.6.0`.
- Eight model loads completed (one per rank). One global training batch entered; the first model forward failed on local rank 5 in the Qwen3 token-embedding path at `torch.nn.functional.embedding` with `RuntimeError: 'weight' must be 2-D`.
- `train_begin` was recorded. There are no `trainer_log` or `train_end` events. The durable event file has 9 JSONL records (8 rank contracts + 1 train-begin), SHA256 `aad31cfd58fceaabf38265c1d1210d71f5e45475a0fb6d861d7140154154d40a`.
- Completed optimizer updates: **0**. No successful full forward, backward, or optimizer application is evidenced; per-rank completed-forward counts were not instrumented and remain unknown.
- Generation requests: 0. Endpoint evaluations: 0.
- No adapter, SFT receipt, checkpoint, or M2 export exists. The run root contains the event file and an empty `trainer_state/` directory only.
- The trainer emitted `No label_names provided for model class PeftModelForCausalLM`; it is recorded as a warning, not established as causal.

The observed exception identifies the failure location but does not establish why the embedding weight was not 2-D. No causal diagnosis or repair was performed after the consumed claim.

## Resource and stop record

Immediately before claim creation, all eight frozen GPU UUIDs were observed with 0 MiB, no compute applications, and the exact runtime preflight passed. Host available RAM was `528,234,725,376` bytes; free disk was `929,264,844,800` bytes. After the failed run, free disk was `929,264,824,320` bytes; all GPUs returned to 0 MiB, no compute application or Task86 runner remained.

No other container or user's process was entered, stopped, or modified. The consumed claim is final. No GRPO, M2 evaluation, M3 training, or endpoint work was started.
