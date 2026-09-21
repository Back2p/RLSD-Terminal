# Formal v2.2 Endless Training-Pool Selection Amendment

Date: 2026-09-21

## Supervisor decision

This amendment changes **only the post-screening training-pool selection rule**
from the earlier authorization in:

- `docs/90_FORMAL_V22_ENDLESS_DIFFICULTY_SCREENING_AUTHORIZATION.md`
- authorization commit `bbdcb77bc8cd1334616c882a92cf64c9506b0071`

All screening mechanics remain unchanged:

- 96 training-screen tasks;
- exactly 8 Qwen3-8B rollouts per task;
- 768 canonical outcomes total;
- frozen seeds 42000..42767;
- frozen model/scaffold/parser/stops/sampling/runtime;
- no early stopping;
- no adaptive replacement;
- no blind-task model calls;
- no training/critic/teacher/formal evaluation.

This amendment MUST be applied before interpreting screening results.

---

## 1. Revised objective

The immediate goal of the 768-rollout screen is:

> **Characterize the full 96-task difficulty distribution and construct the complete eligible training pool.**

Do NOT choose the final number of tasks to use for formal training in this stage.

Training-set size will be decided later by the Supervisor after the complete
pool size and difficulty distribution are known.

---

## 2. Difficulty classification remains unchanged

After all 768 canonical outcomes are finalized, compute successes out of 8 per
task:

- `0/8`: no observed positive reward / currently too hard;
- `1–6/8`: **RL-friendly / eligible training-pool task**;
- `7–8/8`: near-ceiling / low-failure-variance.

The screening must still process **all 96 tasks** regardless of how many
qualifiers have already been observed.

---

## 3. Revised training-pool construction

The canonical eligible training pool is:

> **ALL tasks in the frozen 96-task training-screen window with success count
> in `1–6/8`.**

Do NOT:

- truncate to the first 16;
- select only 16;
- cap the pool at 16, 32, or any other number;
- subsample based on task family;
- subsample based on success rate;
- optimize task composition;
- choose the final formal-training task count.

Preserve each eligible task's frozen `screen_rank` and all 8 screening
outcomes.

The resulting pool may contain, for example, 18, 31, 47, 60, or any other
number of eligible tasks. The exact count is an experimental result.

---

## 4. The old “>=16” rule becomes a descriptive readiness signal only

The prior `>=16` threshold must NOT be used to truncate the training pool.

After screening, report:

- total number of `1–6/8` eligible tasks;
- whether that count is `<16` or `>=16`;
- the complete success-count histogram from `0/8` through `8/8`.

Interpretation:

- `>=16`: sufficient under the previous minimum-readiness heuristic;
- `<16`: small eligible pool and requires Supervisor decision.

Even when `<16`, still write the complete eligible-pool artifact rather than
discarding it or extending the window automatically.

No window extension, threshold relaxation, or historical-task reuse is
authorized.

---

## 5. Required artifact semantics

Always create:

`docs/evidence/formal_v22/endless_v22_training_pool.json`

It must contain **all and only** tasks satisfying `1–6/8`.

Required fields should include at minimum:

- task_id;
- screen_rank;
- qualified_rank;
- ordered_index;
- successes_out_of_8;
- all 8 canonical rollout keys;
- source/tree/SIF identity hashes;
- eligibility reason = `SUCCESS_COUNT_1_TO_6_OF_8`.

Also include pool-level metadata:

- `eligible_task_count`;
- `minimum_readiness_heuristic_16_met`;
- `selection_policy = ALL_1_TO_6_OF_8`;
- `final_training_task_count = UNDECIDED`.

---

## 6. Result status

After successful completion of all 768 canonical outcomes and pool
construction, use:

`ENDLESS_TRAIN_POOL_CHARACTERIZED_AWAITING_SUPERVISOR`

regardless of whether the eligible count is below or above 16.

Use blocker statuses only for actual execution/integrity/storage failures:

- `BLOCKED_ENDLESS_SCREENING_INFRA`
- `BLOCKED_ENDLESS_SCREENING_INTEGRITY`
- `BLOCKED_ENDLESS_STORAGE`

Do not label a fully completed screen as `BLOCKED_ENDLESS_TRAIN_POOL` merely
because fewer than 16 eligible tasks were observed. That is now a scientific
result for Supervisor review, not an automatic protocol failure.

---

## 7. Mandatory stop

After:

1. all 768 canonical outcomes are finalized;
2. the complete 0/8..8/8 distribution is computed;
3. the complete `1–6/8` eligible training pool is written;
4. all evidence is committed and pushed;

STOP.

Do NOT decide:

- how many eligible tasks will actually be used in Formal v2.2 training;
- task sampling weights;
- training updates;
- Hindsight/Hierarchical arm budgets;
- evaluation protocol.

Those decisions belong to the next Supervisor stage.
