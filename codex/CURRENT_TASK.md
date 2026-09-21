# CURRENT TASK — Formal v2.2 Endless 768-Key Difficulty Screening

> Supervisor authorization:
> `docs/90_FORMAL_V22_ENDLESS_DIFFICULTY_SCREENING_AUTHORIZATION.md`
>
> Training-pool selection amendment:
> `docs/91_FORMAL_V22_ENDLESS_TRAINING_POOL_SELECTION_AMENDMENT.md`
>
> Amendment commit:
> `0fe54fdbe9254ed9452aeffc8e0dc67838a8dd3f`
>
> Reviewed Boundary A commit:
> `13eb0235300abe0e585fdd95314aa41435b6e563`
>
> Current authorization:
> **Execute the frozen 768-key Qwen3-8B difficulty screening and characterize
> the COMPLETE eligible training pool.**
>
> Do NOT decide final training task count in this stage.
> Do NOT start optimizer training, Hindsight critic, RLSD teacher, privileged
> guideline generation, blind evaluation, or any formal Hindsight-vs-Hierarchical
> method comparison.

## Objective

Screen all 96 frozen training-screen tasks, obtain the complete 0/8..8/8
difficulty distribution, and construct the complete eligible training pool.

Read and execute exactly:

1. `docs/90_FORMAL_V22_ENDLESS_DIFFICULTY_SCREENING_AUTHORIZATION.md`
2. `docs/91_FORMAL_V22_ENDLESS_TRAINING_POOL_SELECTION_AMENDMENT.md`

The amendment supersedes only the earlier post-screening rule that selected the
first 16 qualifiers.

## Frozen execution

- training-screen tasks: 96
- slots per task: 8
- canonical outcomes: 768
- seeds: 42000..42767
- Qwen3-8B
- Thinking ON
- G=4096
- max_input_length=36608
- horizon=4
- temperature=0.7
- top_p=0.95
- min_p=0
- top_k=-1
- dual stops unchanged
- parser unchanged

Use only the committed Boundary A execution manifest.

All 96 tasks MUST be screened completely. Do not stop after obtaining any fixed
number of qualifiers.

## Difficulty classification

Only after all 768 canonical outcomes are finalized:

- 0/8 = currently too hard
- 1–6/8 = RL-friendly / eligible training-pool task
- 7–8/8 = near ceiling

The canonical training pool is:

> **ALL tasks with 1–6 successes out of 8.**

Do NOT:

- truncate to first 16;
- cap at 16 or 32;
- choose a final training subset;
- choose training task count;
- change task weights;
- extend the 96-task window.

The old `>=16` threshold is now descriptive only:
report whether it is met, but do not use it to truncate or automatically reject
the completed pool.

Always create:

`docs/evidence/formal_v22/endless_v22_training_pool.json`

containing all and only `1–6/8` tasks, with:

- eligible_task_count
- minimum_readiness_heuristic_16_met
- selection_policy = ALL_1_TO_6_OF_8
- final_training_task_count = UNDECIDED

## Critical integrity rules

Before environment execution, seal/fsync raw model output and exact token
metadata.

Before output is sealed:
- same canonical key may be retried after a pure inference-infrastructure
  failure with identical seed/config;
- log aborted request separately.

After output is sealed:
- NEVER request another model sample for that canonical key;
- recover only the same environment/verifier trajectory when exact recovery is
  possible;
- otherwise STOP for Supervisor review.

Known external verifier dependency timeout:
- exactly one verifier-only bounded recovery is permitted for a sealed
  trajectory under unchanged task/source/SIF/runtime/verifier identity;
- no Qwen resample.

Parser-invalid trajectories remain canonical observations and are not retried.

## Resource policy

Preferred frozen topology:

- 8 × RTX 4090
- 2 inference engines × TP=4

Do not reduce resources merely to save cost.

All mutable writes stay under `/mnt/data/ywj`.

Maintain >60 GiB free-space emergency floor.

## Must remain zero

- optimizer updates
- RL training trajectories
- Hindsight critic calls
- RLSD teacher forwards
- privileged guideline uses
- blind-primary model calls
- blind-alternate model calls
- formal evaluation trajectories

## Deliverables

Create/update:

- `docs/evidence/formal_v22/endless_v22_difficulty_rollouts.jsonl`
- `docs/evidence/formal_v22/endless_v22_difficulty_summary.json`
- `docs/evidence/formal_v22/endless_v22_training_pool.json`
- `docs/90_FORMAL_V22_ENDLESS_DIFFICULTY_SCREENING_RESULT.md`

After successful completion, final status:

`ENDLESS_TRAIN_POOL_CHARACTERIZED_AWAITING_SUPERVISOR`

Then commit/push and STOP.

Do not start training automatically.
