# Formal v2.2 controlled training manifest — draft only

Status: `DRAFT_NOT_AUTHORIZED`

This is a control-variable contract, not a training authorization. The final
arm matrix, seeds, task count, update budget, and primary estimand require a
later Supervisor freeze after task-pool calibration.

## Candidate arms

The provisional method family is:

1. `GRPO`: trajectory-level outcome advantage;
2. `HINDSIGHT_TURN`: outcome-aware turn-level credit;
3. `HIERARCHICAL`: turn-level credit followed by detached RLSD action-token
   refinement using the turn-credit sign.

These names and comparisons remain provisional. Direct/single-response RLSD,
Base, or larger teacher/critic ablations are not silently added here.

## Shared variables

Every later formal arm must use byte-identified shared inputs:

- the same Qwen3-8B initial model and base-model hash;
- the same frozen training-task manifest and task/SIF/verifier hashes;
- the same independent evaluation manifest;
- the same interaction horizon and action-format scaffold;
- the same sampling and rollout count;
- the same paired seed set and task schedule;
- the same optimizer, learning-rate, batch, and update budget;
- the same repaired verifier/relay/runtime versions;
- the same checkpoint retention and `update_N_final` semantics;
- the same evaluation checkpoints, seeds, and model-selection rule.

The intended scientific difference is credit assignment. Method-specific
teacher/critic forwards must be recorded as extra computation; they must not
be described as equal-compute by omission.

## Required manifest fields before freeze

```yaml
status: TO_BE_FROZEN
base_model: Qwen3-8B
base_model_hash: TO_BE_FROZEN
train_manifest_hash: TO_BE_FROZEN
eval_manifest_hash: TO_BE_FROZEN
horizon: TO_BE_FROZEN_AFTER_DEV_CALIBRATION
rollouts_per_update: TO_BE_FROZEN
seeds: TO_BE_FROZEN
optimizer_update_budget: TO_BE_FROZEN
checkpoint_policy: update_N_final
primary_estimand: TO_BE_FROZEN
evaluation_source: TO_BE_FROZEN
```

## Required gates

Before any formal optimizer update:

1. train/eval identities and contamination ledger are frozen;
2. the selected training pool has completed model-free runtime qualification;
3. blind identities were frozen before any target-model screening;
4. the H8/H16 decision, if used, is recorded append-only;
5. one zero/one-update integration gate proves rollout → turn credit → token
   mask → loss → backward → optimizer step;
6. final exports have independent loader/forward evidence and hashes.

No result-based task, seed, horizon, threshold, or method changes are allowed
after the first outcome-producing update.
