# CURRENT TASK — Formal v2.3 Diversity-Aware H8 Screening

> Supervisor protocol:
> `docs/109_FORMAL_V23_DIVERSITY_AWARE_SCREEN_PROTOCOL.md`
>
> Protocol commit:
> `935b9bfa5797275241726c5c4d96d32cecd76d97`
>
> Parent H8 freeze:
> `20fa59d014f6ce4df0f6aef8fd92b6076a0d8b49`

## Supervisor correction

Task count alone is not sufficient. Formal screening must now satisfy both:

- enough CORE_MIXED tasks;
- enough semantic task-family diversity.

The frozen horizon and difficulty bands do not change:

- H8
- 0/8 FLOOR
- 1/8 HARD_RESERVE
- 2..6/8 CORE_MIXED
- 7..8/8 NEAR_CEILING

## Precondition

Before any screening work, check whether any canonical formal H8 training-screen
model trajectories were already sealed before this protocol commit.

If yes:

`DIVERSITY_RULE_FREEZE_AFTER_SCREENING_STARTED`

STOP and report. Do not delete/rerun.

If zero, continue.

## Execute

Read and execute exactly:

`docs/109_FORMAL_V23_DIVERSITY_AWARE_SCREEN_PROTOCOL.md`

Required high-level flow:

1. freeze deterministic, model-free type labels;
2. screen initial 96 tasks under the existing H8 × 8 contract;
3. require BOTH:
   - >=32 CORE_MIXED tasks;
   - >=6 native task families with >=3 CORE_MIXED tasks each;
4. if not met, expand in deterministic +32 candidate batches;
5. stop when targets are met or 256 total candidates have been screened;
6. if successful, freeze:
   - all CORE_MIXED tasks,
   - HARD_RESERVE separately,
   - a deterministic 32-task type-balanced training subset;
7. STOP.

## Important

Do NOT selectively add candidates from underrepresented categories. Expansion
must remain ascending ordered-index deterministic.

Do NOT relax difficulty thresholds for diversity.

## Still forbidden

- blind model calls
- H16 formal screening
- changing horizon
- changing difficulty bands
- outcome-driven type relabeling
- training/optimizer
- critic/teacher
- formal evaluation
- reward-based resampling
- cleanup/deletion

## Deliverables

Create/commit/push everything required by Protocol 109.

Then STOP.

Do not start training automatically.
