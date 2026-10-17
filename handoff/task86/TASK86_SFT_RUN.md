# Task86 SFT Run — Attempt 01 Closeout

**Status: FAILED BEFORE TRAINING; ONE-SHOT CLAIM CONSUMED; NO RETRY AUTHORIZED.**

This is an execution-failure record, not an SFT result. The Task86 Issue #1 run was attempted once under the existing authorization. Per its no-retry rule, the run is stopped and the claim/run evidence must remain immutable. No GRPO run or model comparison can proceed because no M2 checkpoint was produced.

## Frozen inputs and preflight

- Host: `lh4090-node031`; source commit: `8aa90331ca0a1e15c1859e46797605899f0f09d0`.
- Runner SHA256: `ffdaa0c222ab062ee582dbb7b439d8bfeefd36a03dbacf29aeec72c055b38267`.
- SFT config SHA256: `e61655bab27d965cccdcf5d598c74008279948c711a782b5db72d5b748bc194b`.
- M0 tree SHA256: `54d03d8193142a59c7ca05cc15cf504d64bd64d52583ebb340871bb4675e43db`.
- Frozen SFT dataset SHA256: `11f52c2d62e69085d1c877e8e6313e45856e7fe99431b0cd0c7dc9149fae9563` (135 action-only examples, 24 verifier-positive source rollouts, 9/10 fitting tasks; 10 held-out tasks excluded).
- Split SHA256: `b529ca5322cff1e7c7dfebf78075ab2a04cb4cc6e5efb953e5a7ec736d8a9b7e`.
- Server preflight status: `TASK86_SFT_PREFLIGHT_READY_ONE_SHOT`.
- Preflight artifact SHA256: `606e6ceaea7e8beb918076db46ee668609dc2595b127477af88d4286f64d2aa8`.
- Preflight resource snapshot: 8 expected RTX 4090 UUIDs; zero allocated MiB and no compute applications; available host RAM 528,280,125,440 bytes; free disk 929,265,061,888 bytes; the run-specific 300,000,000,000-byte disk gate passed.

## Attempt and failure

- Claim: `/mnt/data/ywj/task86_sft_grpo_20261018/status/TASK86_SFT_CLAIM.json`
- Claim SHA256: `da1266b390426b8608b5420b4849805152d5060cabacef5da53aba64b866be64`
- Claim status: `CLAIM_CONSUMED`; `resume=false`; `retry=false`.
- `torchrun` launched 8 ranks. All ranks loaded the frozen M0 checkpoint. Before `Trainer` construction, before dataloader iteration and before `trainer.train()`, every rank raised:

  ```text
  RuntimeError: Task86 effective global batch/world size mismatch
  ```

  at `task86_train_sft.py:434–435`.

- The check compared `training_args.train_batch_size` directly to `WORLD_SIZE` (8). In the pinned Transformers 4.53.0 source, `TrainingArguments.train_batch_size` is computed as `per_device_train_batch_size * max(1, n_gpu)` (installed source line 2159). Under one-GPU-per-rank `torchrun`, that is a per-process quantity, not the global effective batch. The intended global batch is derived from per-device batch × accumulation × distributed world size. The exception did not log the runtime values, so the exact rank-local values are not claimed as recorded; the faulty comparison is confirmed by the pinned implementation.

## Actual counts and preserved state

| Metric | Observed |
|---|---:|
| Distributed ranks started | 8 |
| Model loads | 8 (one per rank; weights loaded before the guard failed) |
| Training forward microbatches | 0 |
| SFT optimizer updates | 0 |
| Generation requests / rollouts | 0 |
| Endpoint evaluations | 0 |
| Adapter, checkpoint, or M2 export | None |

The run root remains present and empty. No trainer event file or completion receipt exists. After the ranks exited, the read-only check found no Task86 process, no GPU compute application, and all GPUs back at 0 MiB. Disk was 929,265,041,408 bytes free. The claim and preflight artifacts were not altered or deleted.

## Decision boundary

This failed one-shot does not establish anything about SFT effectiveness. It is an engineering startup failure after model loading but before training. The claim is consumed, so this report does **not** authorize a code repair followed by another launch, GRPO, M0/M2/M3 evaluation, or any replacement attempt. To continue the SFT→GRPO study, the owner must explicitly issue a new replacement-SFT authorization and bind it to a newly reviewed runner/config/claim; do not reuse or rewrite this claim or run root.
