# Task98-PROD attempt-03 RCA — CPU merge rejected controller GPU mask

**Incident time:** 2026-10-20 (Asia/Shanghai) 07:18, server snapshot at
2026-10-19T23:19:08Z  
**Classification:** `ENGINEERING_EXECUTION_FAILURE / MERGE_PREFLIGHT / CLAIM_CONSUMED`  
**Attempt:** `attempt-03`, source commit
`f321126d4dc9081e823126e59ddbe0231adbff03`  
**Decision:** sealed. No resume, manual merge continuation, retry, fourth
training claim, or evaluation.

## Evidence

- Full-chain claim SHA256:
  `c6d943be37b8e38d44044fe777feb87381b373ffbe63bfcebdb35a29a5bfa0d9`.
- Failure receipt:
  `/mnt/data/ywj/task98_prod_expanded_sft_grpo_20261020/attempts/attempt-03/TASK98_TRAIN_CHAIN_FAILURE.json`, SHA256
  `f70b66b65e7ac4268eaeffb5e636ad92ca4f5efd72f40690df5e051694b95a4d`.
- SFT receipt:
  `/mnt/data/ywj/task98_prod_expanded_sft_grpo_20261020/attempts/attempt-03/sft/TASK98_SFT_RECEIPT.json`, SHA256
  `311ca846daec7b78793c29f3d471c464c77cb1d2122807f0af53be5f93f07fc8`.
- SFT stage-complete record SHA256:
  `ba1632dfe3d14658e5566596a82a885db7789db651aff9014186ee860b492cba`.
- SFT adapter tree SHA256:
  `80ebf609e3a52a8e853d2ca4c44cf479b65deba321bf2c5a39d38d7a84d5d07b`.
- SFT torchrun log SHA256:
  `05bea76092ec3f84eeec6388ca9d4605f2765c6a23df8eda48715002894fe402`.
- Exact exception:
  `RuntimeError: Task98 M2' merge requires CUDA_VISIBLE_DEVICES empty`.
  Failure receipt says `failed_stage=MERGE`,
  `merge_receipt_exists=false`, `grpo_stage_claim_exists=false`,
  `completed_grpo_receipt_exists=false`, `eval01_claim_exists=false`, and
  `retry_or_resume_allowed=false`.

## What completed in attempt-03

SFT is a completed stage, not a completed Task98 experiment:

- 34/34 Trainer global updates; `torch.optim.AdamW.register_step_post_hook`
  observed 34 applies on each of ranks 0–7.
- 265/265 positive Action examples, 7 zero-weight padding rows; 272 unique
  rows seen. All 26,654 real Action tokens were accounted for, while 679
  padding Action tokens were excluded from loss.
- Eight rank-wise parameter digests were recorded; all eight changed.
- Finite training metrics; `train_loss=0.08251179283594384`, training time
  119.183 seconds. Adapter contains 11 files / 46,603,571 bytes.
- SFT receipt reports 8 model loads, 0 generation requests, 0 critic calls,
  and 0 endpoint evaluations.

The SFT adapter and receipt remain immutable attempt evidence. They are not a
merged M2′, and must not be used to continue this consumed chain.

## Confirmed causal chain

1. Attempt-02 exposed that an empty controller
   `CUDA_VISIBLE_DEVICES` causes the later GRPO environment snapshot to hide
   all GPUs. Attempt-03 therefore requires the controller to retain the exact
   frozen ordered eight-GPU UUID list.
2. The SFT launcher passes a GPU-visible environment to the SFT child; that
   child performs the authorized eight-rank SFT. It does not change the
   controller process environment.
3. After validating the SFT receipt, `task98_prod_runner.execute()` invokes
   `merger.execute_merge()` in-process
   (`task98_prod_runner.py:1176`).
4. Before any merge staging/output operation,
   `task98_merge_executor.validate_merge_inputs()` requires the current
   process environment to have `CUDA_VISIBLE_DEVICES == ""`
   (`task98_merge_executor.py:131`). The controller still has the required
   eight UUIDs, so this check raises. The exception handler writes the failure
   receipt; no merge receipt or M2′ tree is produced.

This is a confirmed orchestration environment-contract conflict. It is not a
SFT-quality result or a GRPO result. The immediate error is before the merge
operation; the issue is that production stage environment requirements were
not isolated at the call boundary.

## Safe repair direction for a separately authorized future run

Use a stage-scoped environment for the CPU merge: save whether and what
`CUDA_VISIBLE_DEVICES` existed, set it to the empty string only for the
merge call, assert CUDA was not initialized, and restore the original exact
UUID string in `finally` (including when merge fails). Keep the GRPO controller
visibility gate pinned to the exact ordered UUID list. Add tests through the
runner's actual merge-stage dispatch path proving (a) merge sees an empty mask,
(b) GRPO later sees the original mask, and (c) both normal and exceptional
merge exits restore it. This document does **not** authorize executing or
resuming merge, training, or evaluation.

## Stop and resource evidence

Attempts 01, 02, and 03 consume the complete three-claim training limit in
Issue #17. No fourth claim is permitted under the current authorization. The
runner exited with status 1. A post-exit read-only check found no Task98,
torchrun, or Ray training process; all eight frozen GPU UUIDs reported 0 MiB.
At 2026-10-19T23:19:08Z, `/mnt/data/ywj` had 730,210,590,720 bytes available
and RAM `MemAvailable` was 526,296,768,512 bytes. No unrelated process or
container was touched; no cleanup was performed.

## Scientific interpretation

Task98 produced no M2′, no GRPO update/rollout, and no DEV40 result. Its
expanded-SFT→GRPO hypothesis remains untested. The correct endpoint status is
`NOT EVALUATED`, not 0/40. The separate SFT stage is documented above, but
does not support a Task98 model-capability claim without a valid merged model
and frozen evaluation.
