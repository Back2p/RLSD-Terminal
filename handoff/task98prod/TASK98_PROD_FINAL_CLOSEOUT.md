# Task98-PROD final closeout

**Final state: `TRAIN_CHAIN_FAILED_CLAIM_CONSUMED / ATTEMPT_BUDGET_EXHAUSTED`.**
The requested complete M0 → expanded SFT → M2′ merge → GRPO5U/80 → DEV40
result was **not obtained**. This report is not a model-effect closeout.

## Attempt ledger

| Attempt | Stage reached | Terminal result | Scientific result? |
|---|---|---|---|
| 01 | SFT startup | Optimizer hook failed before first training batch; sealed | No |
| 02 | SFT 34/34, M2′ merge complete | GRPO preflight rejected empty controller `CUDA_VISIBLE_DEVICES`; sealed | No GRPO/eval result |
| 03 | SFT 34/34 | CPU merge preflight required an empty `CUDA_VISIBLE_DEVICES`, conflicting with the exact eight-UUID controller environment needed by GRPO; sealed | No M2′/GRPO/DEV40 |

All three full-chain training claims authorized by Issue #17 are consumed.
Attempt-03 is not resumed. Its adapter is not manually merged or used as a
new initialization. No fourth claim is created. No Task98 evaluation claim
exists, so no evaluation was started.

## Attempt-03 evidence

- Source commit: `f321126d4dc9081e823126e59ddbe0231adbff03`.
- Claim SHA256: `c6d943be37b8e38d44044fe777feb87381b373ffbe63bfcebdb35a29a5bfa0d9`.
- Failure receipt SHA256:
  `f70b66b65e7ac4268eaeffb5e636ad92ca4f5efd72f40690df5e051694b95a4d`.
- SFT receipt SHA256:
  `311ca846daec7b78793c29f3d471c464c77cb1d2122807f0af53be5f93f07fc8`.
- SFT adapter tree SHA256:
  `80ebf609e3a52a8e853d2ca4c44cf479b65deba321bf2c5a39d38d7a84d5d07b`.
- SFT: 34/34 global Trainer updates; AdamW post-step hook 34 applies on
  each rank 0–7; 265 genuine Action examples; 7 zero-gradient pads; 272
  unique loader rows; 26,654 real Action tokens; 679 padding Action tokens
  excluded from loss; 8/8 changed rank digests; finite metrics;
  `train_loss=0.08251179283594384`; 119.183 seconds.
- Failure: `RuntimeError: Task98 M2' merge requires CUDA_VISIBLE_DEVICES
  empty`, before merge staging, M2′ output, and merge receipt.
- GRPO: 0 updates, 0 training rollouts/generation requests, no GRPO stage
  claim. DEV40: 0 trajectories; result is `NOT EVALUATED`, not 0/40.

The confirmed causal analysis and future stage-scoped environment repair
direction are in
[`TASK98_PROD_ATTEMPT03_MERGE_ENV_FAILURE_RCA.md`](evidence/TASK98_PROD_ATTEMPT03_MERGE_ENV_FAILURE_RCA.md).

## Post-exit safety snapshot

At `2026-10-19T23:19:08Z` on `lh4090-node031`: no Task98/torchrun/Ray training
worker remained; all eight frozen GPUs reported 0 MiB; `/mnt/data/ywj` had
730,210,590,720 bytes available; RAM `MemAvailable` was 526,296,768,512
bytes. The attempt, claims, adapter, logs and receipts were preserved. No
other user process/container was touched and no cleanup was done.

## Scientific conclusion

The expanded SFT → GRPO hypothesis remains **untested**. The valid SFT stage
receipt demonstrates that the 48-trajectory/265-Action-example SFT stage
completed under the frozen contract, but without a valid M2′ merge, GRPO
training, and the frozen DEV40 evaluation it does not establish improved
capability. Historical comparisons remain M0 20/40, M2 9/40, M3 24/40,
Task88 B-v3 15/40, Task96 Hindsight 8/40. They are context only and are not
combined with this incomplete attempt.

Any future Task98 run requires a new explicit Supervisor decision/authorization
that changes the exhausted claim budget and binds a newly source-pinned,
stage-isolated environment implementation. Until then: stop production GPU
work; preserve all attempt assets.
