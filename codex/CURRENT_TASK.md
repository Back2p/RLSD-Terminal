# CURRENT TASK — Formal v2.3 Pre-Training Readiness Gate

> Supervisor protocol:
> `docs/110_FORMAL_V23_PRETRAINING_READINESS_PROTOCOL.md`
>
> Protocol commit:
> `bf8bbce739f01635af068809ad566fe32c67accf`

## Goal

Do not start the formal main training yet.

Before training, establish:

1. aggressively reclaimed project-local disk space;
2. canonical current Formal-v2.3 assets independent of historical roots;
3. final diversity-aware H8 screening result;
4. actual CORE_MIXED count and family distribution;
5. balanced candidate train pools for N=32/40/48/56/64 where available;
6. measured per-method runtime and storage growth using DEV-only engineering
   one-update benchmarks;
7. the largest train-pool size that fits the user's 2–3 day preferred budget
   and 4-day hard maximum;
8. a frozen small Terminal-Bench external-validation plan.

## Requested final experimental conditions

The future controlled main comparison must contain:

- BASE (original Qwen3-8B, no training)
- GRPO
- PURE_RLSD
- HINDSIGHT
- HINDSIGHT_RLSD

on the same frozen task distribution.

Do not drop an arm or reduce the 3-seed planning target merely to fit time
without Supervisor review.

## Immediate precondition

Check read-only whether any formal H8 training-screen canonical rollout was
already sealed before Protocol 110.

If yes, STOP and report:

`PRETRAINING_READINESS_AFTER_SCREENING_STARTED`

Do not delete/rerun it.

If zero, execute Protocol 110.

## Storage cleanup

The user authorizes aggressive cleanup of old RLSD-Terminal project artifacts
that are not needed by current Formal-v2.3, after:

- preserve/canonicalization manifest;
- ownership check;
- live-process dependency check;
- GitHub evidence-seal check.

Do not touch unrelated AgentWorld/other-user/system assets.

Preferred free-space target: >=1.5 TB.
Minimum main-training planning gate: >=1.0 TB.

## Still forbidden

- formal main training
- blind model calls
- formal evaluation
- changing H8
- changing frozen difficulty bands
- outcome-driven task admission
- deleting current Qwen3-8B/current Formal-v2.3 assets
- deleting other projects/users' data

## Deliverables

Create/commit/push everything required by Protocol 110.

Then STOP.

Supervisor will review the cleanup, final train-pool distribution, measured
runtime/storage projection, and choose the largest feasible training-pool size
before authorizing main training.
