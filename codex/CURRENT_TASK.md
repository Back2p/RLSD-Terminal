# CURRENT TASK — Formal v2.2 Positive-Control Root Cause + Runtime Repair Gate

> Supervisor protocol:
> `docs/94_FORMAL_V22_POSITIVE_CONTROL_ROOT_CAUSE_AND_REPAIR.md`
>
> Freeze commit:
> `c3f0819288e88e2b1194724303eb0ffe7d4f239f`
>
> Parent audit commit:
> `594e2dbd010b537aec3e0f180714d584d6c02992`
>
> Current screening status:
> TERMINATED AS VALID DIFFICULTY SCREEN.
>
> The 144 sealed zero-reward outcomes remain immutable evidence but are now
> classified as `INVALIDATED_BY_POSITIVE_CONTROL_FAILURE`.
>
> Do NOT resume key 145 or any other Qwen key.

## Objective

Determine why the same runtime-qualified Endless tasks that previously passed
reference-solution final reward=1 now return reward=0 through the screening
runtime path.

The immediate problem is runtime/verifier plumbing, not task difficulty and not
the Hierarchical Credit algorithm.

## Required work

Execute exactly:

`docs/94_FORMAL_V22_POSITIVE_CONTROL_ROOT_CAUSE_AND_REPAIR.md`

### First four tasks

Use screen ranks 1..4:

- `task_000000_7f5e2ef2`
- `task_000000_f6529d5b`
- `task_000000_cd25eca8`
- `task_000000_5b2cfec6`

For each:

1. locate and reconcile original runtime-qualification evidence;
2. prove task/source/SIF identity matches current screening identity;
3. reproduce original qualification contract (Path Q);
4. reproduce current screening contract (Path S);
5. capture exact runtime/verifier differential;
6. identify a causal difference, not merely a correlation.

## Minimal repair

Only if a concrete cause is demonstrated:

- patch the minimum runtime plumbing needed to restore the original accepted
  qualification contract;
- do not modify task/verifier/reference solution;
- do not change model/scaffold/horizon/parser/sampling.

Then validate on screen ranks 1..8:

- pristine reward=0;
- official reference solution;
- repaired screening verifier path reward=1;
- require 8/8 PASS.

If the repair gate fails, STOP. No repeated ad-hoc patch loop.

## Important scientific boundary

Do NOT address the horizon=4 problem in this task.

The prior audit already found:
- parser-valid rollout gate = 72.22% (<80%);
- 90.97% of trajectories hit horizon=4;
- most horizon-hit trajectories were still issuing commands;
- historical Endless screening used max_turns=8.

Those will be handled in a separate DEV-only scaffold calibration after the
reward path is repaired.

## Forbidden

- new Qwen/model calls;
- resampling the 144 invalidated trajectories;
- resuming the remaining 624 keys;
- changing frozen task order/split;
- touching blind task difficulty;
- optimizer/training;
- critic;
- teacher;
- formal evaluation.

## Deliverables

Create/commit/push:

- `docs/94_FORMAL_V22_POSITIVE_CONTROL_ROOT_CAUSE_RESULT.md`
- `docs/evidence/formal_v22/endless_v22_positive_control_root_cause.json`

Allowed final statuses:

- `POSITIVE_CONTROL_RUNTIME_REPAIRED_8_OF_8_PASS`
- `POSITIVE_CONTROL_ROOT_CAUSE_IDENTITY_DRIFT`
- `POSITIVE_CONTROL_ROOT_CAUSE_UNRESOLVED`
- `POSITIVE_CONTROL_REPAIR_VALIDATION_FAILED`
- `POSITIVE_CONTROL_DIAGNOSTIC_INFRA_BLOCKED`

Then STOP and wait for Supervisor review.
