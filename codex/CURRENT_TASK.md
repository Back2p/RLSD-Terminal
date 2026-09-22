# CURRENT TASK — Formal v2.3 H8 Difficulty Screening

> Supervisor protocol:
> `docs/108_FORMAL_V23_H8_DIFFICULTY_SCREEN_PROTOCOL.md`
>
> Protocol commit:
> `20fa59d014f6ce4df0f6aef8fd92b6076a0d8b49`
>
> Accepted DEV result:
> `6780ec0660e2e3e1b910e3d1752472aefabdfffb`

## Supervisor decision

The DEV scientific diagnostic remains:

`DEV_HORIZON_INCONCLUSIVE`

The formal experimental-design horizon is now frozen as:

`FORMAL_HORIZON_FROZEN_H8`

This is not a relabeling of the DEV result.

Reasons:

- H16 gained only +2/80 successes;
- 0/5 H8 floor tasks became non-floor under H16;
- H8 horizon-hit fraction was already 0;
- H16 had slightly worse parser-invalid / timeout rates;
- H16 produced one context-limit event;
- no predeclared H16 clear-support criterion was met.

## Execute

Read and execute exactly:

`docs/108_FORMAL_V23_H8_DIFFICULTY_SCREEN_PROTOCOL.md`

Use only the frozen 96-task training-screen manifest.

Run:

- horizon: H8 only
- 8 rollouts/task
- 96 tasks
- total canonical trajectories: 768
- seeds: 70000..70767 using the frozen formula

Difficulty bands are frozen before model outcomes:

- 0/8 = FLOOR
- 1/8 = HARD_RESERVE
- 2..6/8 = CORE_MIXED
- 7..8/8 = NEAR_CEILING

Frozen train-pool rule:

- include all CORE_MIXED tasks;
- if fewer than 16 CORE_MIXED, append HARD_RESERVE tasks by ascending manifest
  rank until 16;
- if still fewer than 16, STOP;
- never fill with FLOOR or NEAR_CEILING.

## Formal-pool isolation

Do NOT touch:

- blind primary 16
- blind alternate 8

Blind model calls must remain zero.

## Still forbidden

- H16 formal screening
- changing horizon after seeing results
- changing difficulty thresholds
- task replacement after model exposure
- GRPO/Hindsight/Hierarchical training
- optimizer updates
- critic/teacher
- privileged guideline
- formal evaluation
- reward-based resampling
- cleanup/deletion

## Deliverables

Create/commit/push everything required by Protocol 108.

Then STOP.

Do not start training automatically.
