# Supervisor Review — Task 10 Formal Protocol Freeze

Date: 2026-09-15
Reviewed commit: `d2c2c53db9f4f7081dbde448c9d6359c92fda37e`

## Decision

**APPROVED FOR FORMAL TASK 11 EXECUTION.**

Task 10 successfully froze a scientifically interpretable PoC protocol before formal training. The task-set construction, held-out isolation, paired seed design, runtime budget, primary endpoint, and pre-outcome analysis procedure are acceptable for the intended research-stage claim.

This approval is for a controlled PoC, not for a publication-grade significance claim.

## What is accepted

1. Six training tasks are verifier-valid and mixed-signal at the frozen Qwen3-8B operating point.
2. Eight held-out tasks are disjoint from training and receive no oracle metadata.
3. Baseline and Terminal-RLSD use the same model initialization, GRPO objective, reward, task schedule, rollout limits, optimizer, and training seeds `[11, 23, 37, 53, 71]`.
4. Formal training budget is fixed at 20 optimizer updates per condition/seed.
5. Primary endpoint is fixed before outcome inspection: update-20 held-out task-averaged success rate.
6. Held-out evaluation uses fixed seeds `[101, 103, 107, 109, 113, 127, 131, 137]`, student-only inference, no teacher forward, and no optimizer update.
7. Analysis preserves method pairing and does not use pooled trajectory-level significance as the headline result.
8. Task 10 did not start formal baseline or RLSD training.

## Required pre-outcome amendment

`docs/22_FORMAL_POC_V1_PREREGISTRATION_AMENDMENT_01.md` records two non-substantive corrections made before Task 11:

- primary evaluation cost arithmetic is 640 trajectories, not 80;
- `lambda=0.5`, `reweight_clip_range=0.2`, and `oracle_required=true` are now explicit in both condition config files rather than inherited implicitly from code defaults.

Neither correction changes treatment, endpoints, task membership, seeds, or training budget.

## Interpretation boundary

The formal PoC may support statements such as:

> Under this fixed six-task Endless training pool and eight-task held-out evaluation, Terminal-RLSD changed learning behavior and produced a measurable paired difference relative to plain GRPO across five seeds.

It must **not** be generalized to all terminal-agent tasks, all model sizes, or statistical significance beyond what the frozen analysis supports.

The main remaining scientific risks are:

- five-seed variance;
- only six training tasks;
- held-out composition includes boundary/easy/hard strata rather than a large representative benchmark;
- task difficulty was estimated at the Qwen3-8B base-model operating point.

These are limitations to report, not reasons to alter the frozen protocol after Task 11 begins.

## Execution rule

Once Task 11 starts, no hyperparameter, task membership, seed list, endpoint, evaluation seed, or analysis rule may be changed based on observed formal outcomes.

Runtime-only fixes are allowed only when they preserve algorithm/data semantics, must be documented before resumption, and must be applied symmetrically to paired baseline/RLSD runs where relevant.
