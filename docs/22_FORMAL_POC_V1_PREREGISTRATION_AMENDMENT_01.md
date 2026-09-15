# Formal Terminal-RLSD PoC v1 — Preregistration Amendment 01

Date: 2026-09-15
Status: pre-outcome amendment, made before any formal Task 11 training run.

This amendment does **not** change the hypothesis, train/held-out task membership, seed lists, update budget, evaluation seeds, primary endpoint, analysis method, optimizer, rollout limits, or algorithm.

## Amendment A — evaluation trajectory arithmetic

`docs/20_FORMAL_POC_V1_PREREGISTRATION.md` contains a cost-paragraph arithmetic typo stating that the final primary evaluation requires 80 trajectories in total across both methods and five seeds.

The frozen protocol itself is unambiguous:

- 8 held-out tasks;
- 8 fixed evaluation rollouts per task;
- 2 conditions;
- 5 training seeds / final checkpoints.

Therefore the primary final-checkpoint evaluation requires:

`8 × 8 × 2 × 5 = 640` evaluation trajectories.

This correction affects only the cost accounting, not the endpoint definition.

## Amendment B — explicit RLSD parameter materialization

The preregistration specifies Terminal-RLSD `lambda=0.5` and reweight clip range `0.2`, while the original condition JSON files relied on the validated SkyRL patch defaults for these values.

Before formal training, both condition files were updated to explicitly include identical frozen RLSD parameter fields:

```json
"terminal_rlsd": {
  "enabled": <false for baseline / true for RLSD>,
  "lambda": 0.5,
  "reweight_clip_range": 0.2,
  "oracle_required": true,
  "evidence_dir": <condition-specific path>
}
```

The baseline remains disabled and does not run a teacher forward. The purpose is only to remove an implicit-default dependency and strengthen reproducibility.

The mechanical config-equivalence gate remains unchanged: condition differences are limited to the Terminal-RLSD enabled flag, evidence path, run name, checkpoint path, and export path.

## Integrity statement

No formal baseline or Terminal-RLSD outcome was observed before this amendment. Task 10 explicitly stopped before formal training. These changes are therefore pre-outcome clarifications, not result-driven modifications.
