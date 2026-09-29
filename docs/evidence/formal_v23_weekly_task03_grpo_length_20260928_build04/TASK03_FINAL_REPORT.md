# TASK03 final report — GRPO training-length curve

**Status:** sealed; Protocol 159 selection rule applied after Protocol 162 compatibility recovery.  
**Scope:** one seed (17), N20 common-survivor in-pool development curve; not a formal or held-out result.

## Frozen design and execution

- Student: the frozen Qwen3-8B at `/mnt/data/ywj/seta_reproduction_20260826/models/Qwen3-8B`.
- GRPO full fine-tuning, seed 17, H8, 4 tasks/update, 4 rollouts/task, 20 optimizer updates, 320 canonical training rollouts.
- Resolved learning rate `1e-6`; unchanged optimizer, rollout, verifier, and task schedule. The frozen schedule and configuration are preserved under this report's parent evidence root.
- Training process exit code 0. The independent optimizer-step ledger contains 20 finite `optimizer_step_success` events for steps 1–20. The accounting ledger records 320 completed reward rollouts and 2,063 target-model generation-request attempts.
- Recorded run interval: 2026-09-28 16:56:26–21:15:46 UTC (4 h 19 min 20 s).
- No critic or teacher work was part of GRPO. The only evaluations were the four in-pool development endpoints above; no blind, external formal-benchmark, or Terminal-Bench evaluation was run.

## Runtime-matched endpoint curve

All four rows below use the same frozen 40-key endpoint manifest, SHA256 `c533f7fc3df832e96ae40bad1c5e66f7ba5d9c2216cfc4c0edd3d5d1dc0a1864`. Each endpoint completed 40/40 keys; endpoint optimizer, critic, and teacher counts were zero.

| Condition | Updates | Success | Model requests | Parser failures | Runtime failures | Timeouts |
|---|---:|---:|---:|---:|---:|---:|
| Runtime-matched BASE Qwen3-8B | 0 | 22/40 (55.0%) | 270 | 20 | 0 | 0 |
| GRPO U5 | 5 | 14/40 (35.0%) | 256 | 20 | 0 | 0 |
| GRPO U10 | 10 | 20/40 (50.0%) | 268 | 31 | 0 | 0 |
| GRPO U20 | 20 | 21/40 (52.5%) | 253 | 27 | 0 | 0 |

The pre-registered rule is `Smax=max(S5,S10,S20)` and `U*=min(u in {5,10,20}: Su >= Smax-1)`. Here `Smax=21`, threshold `20`, and **U*=10**. This is a development-cost preference, not evidence of statistical equivalence or a claim that U10 is generally optimal.

## Integrity and sealing

- The TASK03 result tree's 309-entry `SHA256SUMS` verifies locally; the nested U20 endpoint checksum manifest verifies locally.
- GitHub main commit `248e1b300005ddf4d51edc7150a4ebe8c7018e2b` records reverse verification of 91 changed files, 91/91 exact content hashes. The working tree was clean and `HEAD == origin/main` at verification.
- Protocol 162's U5/U10/U20 export-compatibility work was metadata/architecture compatibility only; it did not change model weights or rerun training.
- At the read-only remote snapshot on 2026-09-29 10:57 UTC, `/mnt/data` had 1,544,205,721,600 bytes free and all eight RTX 4090s reported 0 MiB used. A long-lived unrelated proxy and an old Apptainer process were observed and left untouched.

## Interpretation boundary

These are descriptive, single-seed, in-pool measurements on a fixed N20 pool. They do not establish held-out generalization, statistical significance, or stable improvement. U5's lower score and U10/U20 values are reported without post-hoc checkpoint substitution. No additional model run is justified by this report itself.
