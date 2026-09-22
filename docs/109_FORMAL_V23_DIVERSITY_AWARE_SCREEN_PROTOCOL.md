# Formal v2.3 — Diversity-Aware H8 Difficulty Screening Protocol

Date: 2026-09-22

## 0. Supersession

This protocol supersedes the train-pool completion rule in:

`docs/108_FORMAL_V23_H8_DIFFICULTY_SCREEN_PROTOCOL.md`

while preserving its already-frozen scientific choices:

- formal horizon = H8;
- exact Qwen3-8B model identity;
- exact generation/runtime contract;
- difficulty bands:
  - 0/8 FLOOR
  - 1/8 HARD_RESERVE
  - 2..6/8 CORE_MIXED
  - 7..8/8 NEAR_CEILING
- no blind model calls;
- no training before screening freeze.

The reason for this amendment is methodological: training-pool adequacy depends
on both **task count** and **task-type diversity**. This amendment must be
frozen before formal training-screen model outcomes are inspected.

## 1. Precondition: no prior formal-screen outcome exposure

Before any new work, inspect existing server artifacts read-only.

If any canonical formal H8 training-screen model trajectory was sealed before
this protocol commit, STOP and report:

`DIVERSITY_RULE_FREEZE_AFTER_SCREENING_STARTED`

Do not delete or rerun anything.

If zero formal training-screen model trajectories exist, continue.

## 2. Frozen task-family taxonomy

Use the following primary semantic families, motivated by the native Endless
Terminals task distribution:

1. `FILE_OPERATIONS`
2. `LOG_MANAGEMENT`
3. `DATA_PROCESSING`
4. `TEXT_PROCESSING`
5. `SCRIPTING_AUTOMATION`
6. `ARCHIVE_COMPRESSION`
7. `DATABASE_OPERATIONS`
8. `SYSTEM_TOOLING_OTHER`

The first seven correspond to the major task families described by Endless
Terminals; the eighth is a required fallback for system/config/package/git/
container/tooling tasks that do not cleanly fit the first seven.

## 3. Type assignment must be model-free and outcome-independent

Before screening rewards are observed, assign a primary family to every
candidate that could be screened in this protocol.

Candidate universe for type labeling:

- the frozen 96 training-screen tasks;
- then every eligible clean ordered-universe candidate after the current final
  replacement boundary, in ascending ordered_index, up to ordered_index needed
  to cover a maximum of 256 screened tasks total.

Type labels may use only:

- instruction text;
- task metadata;
- canonical task files;
- reference-solution command vocabulary if needed for disambiguation.

Type assignment MUST NOT use:

- target-model outputs;
- rewards/pass rates;
- learned difficulty;
- blind outcomes.

Implement a deterministic rule-based classifier and freeze:

- classifier source SHA256;
- ordered rule precedence;
- keyword/command vocabulary;
- per-task primary family;
- optional secondary labels;
- evidence snippets/features used for classification.

Ambiguous tasks fall to `SYSTEM_TOOLING_OTHER`; do not manually relabel after
screening outcomes.

## 4. Frozen quantity + diversity targets

The target train pool must satisfy BOTH:

### Quantity target

At least:

`32 CORE_MIXED tasks`

### Diversity target

Among the seven native families
(FILE_OPERATIONS through DATABASE_OPERATIONS):

- at least **6 distinct native families** must be represented by CORE_MIXED
  tasks; and
- each represented native family counted toward this gate must contain at least
  **3 CORE_MIXED tasks**.

`SYSTEM_TOOLING_OTHER` may be used in training but does not count toward the
6-family minimum.

No single primary family may constitute more than 40% of the **balanced
training subset** defined below.

## 5. Screening expansion schedule

Screen in deterministic ascending-manifest/ordered-index batches.

### Batch 0

Screen the already frozen 96 training-screen tasks:

- H8 only;
- 8 rollouts/task;
- 768 canonical trajectories if all complete.

After the batch, apply the already-frozen difficulty bands.

### Expansion

If BOTH quantity and diversity targets are not met:

- append the next 32 eligible clean candidates in ascending ordered_index;
- assign/freeze type labels before any model call for that batch;
- run exactly 8 H8 rollouts/task under the same model/runtime/seed contract;
- recompute cumulative CORE_MIXED count and type coverage.

Repeat in +32-task batches until either:

A. both targets are met; OR
B. total screened candidate count reaches 256.

Do not selectively screen only categories that appear underrepresented.
Candidate expansion remains ordered-index deterministic so type/reward outcomes
cannot steer candidate admission.

## 6. Seed schedule for expansion

Preserve Protocol 108 seeds for the initial 96:

`70000..70767`

For every later screened candidate, define:

- `global_screen_rank` = 0-based rank across the full cumulative deterministic
  screening stream;
- slot = 0..7;
- seed = `70000 + global_screen_rank * 8 + slot`.

Thus seeds remain unique and deterministic as the stream expands.

## 7. Difficulty bands remain unchanged

For each task after exactly 8 valid H8 rollouts:

- 0/8 = FLOOR
- 1/8 = HARD_RESERVE
- 2..6/8 = CORE_MIXED
- 7..8/8 = NEAR_CEILING

Do not relax difficulty thresholds to satisfy diversity.

A rare category with no CORE_MIXED tasks remains underrepresented; do not
promote FLOOR or NEAR_CEILING tasks merely for category balance.

## 8. Final pool construction

### 8.1 Full eligible train pool

If screening stops with targets met:

- retain ALL CORE_MIXED tasks as the full candidate train pool;
- retain HARD_RESERVE separately;
- exclude FLOOR and NEAR_CEILING from the primary train pool.

### 8.2 Balanced training subset

Freeze an additional `balanced_train_subset` for controlled method
experiments.

Target subset size:

`32 tasks`

Selection is deterministic and type-aware:

1. start from CORE_MIXED only;
2. traverse native families in the fixed order in Section 2;
3. take tasks within each family in ascending global_screen_rank;
4. first allocate 3 tasks to each available native family until the 6-family
   minimum is satisfied;
5. fill remaining slots round-robin across all represented families, then
   SYSTEM_TOOLING_OTHER if needed;
6. enforce max 40% from any one primary family.

If >=32 CORE_MIXED exist but no 32-task subset can satisfy the diversity
constraints, continue screening until the 256-candidate cap.

### 8.3 Hard reserve

HARD_RESERVE 1/8 tasks are not part of the primary 32-task balanced subset.

Only if total CORE_MIXED <32 at the 256-candidate cap may the Supervisor later
authorize a separate fallback. Do not automatically fill with 1/8 under this
protocol.

## 9. Stop conditions

### Success

If quantity + diversity targets are met and a valid 32-task balanced subset is
constructible:

`FORMAL_H8_DIVERSITY_AWARE_SCREEN_COMPLETE`

### Quantity insufficient

At 256 screened candidates:

`FORMAL_CORE_MIXED_QUANTITY_INSUFFICIENT`

if CORE_MIXED <32.

### Diversity insufficient

At 256 screened candidates:

`FORMAL_CORE_MIXED_DIVERSITY_INSUFFICIENT`

if CORE_MIXED >=32 but the diversity gate/subset cannot be satisfied.

Then STOP for Supervisor review.

## 10. Training sampling implication

This protocol does NOT start training.

It freezes the future controlled-comparison principle:

- GRPO, Hindsight, and Hierarchical must use the exact same frozen task pool;
- primary controlled experiments should use the same 32-task
  `balanced_train_subset`;
- task-family sampling should be identical across methods;
- any larger-pool experiment must also use identical sampling across methods.

This prevents a method from gaining an advantage through a different task mix.

## 11. Infrastructure/retry policy

Retain Protocol 108:

- reward 0 is valid data;
- parser-invalid model behavior is valid data;
- no reward-based retry;
- one retry only for a clearly external infrastructure failure before a usable
  trajectory is sealed;
- second infra failure => STOP `FORMAL_SCREEN_INFRA_BLOCKED`.

## 12. Blind isolation and forbidden actions

Still forbidden:

- blind primary/alternate model calls;
- H16 formal screening;
- changing H8;
- changing difficulty bands;
- outcome-driven candidate ordering;
- outcome-driven manual type relabeling;
- training/optimizer;
- critic/teacher;
- privileged guideline use;
- formal evaluation;
- cleanup/deletion of evidence.

## 13. Deliverables

Create/commit/push:

1. `docs/109_FORMAL_V23_DIVERSITY_AWARE_SCREEN_RESULT.md`
2. frozen type-classifier source/config + SHA256
3. candidate type manifest
4. cumulative screening rollouts ledger
5. per-task difficulty + primary-family table
6. per-batch summary
7. CORE_MIXED full manifest
8. HARD_RESERVE manifest
9. 32-task `balanced_train_subset.json` if success
10. family distribution summary
11. infra retry ledger
12. exact counters

Then STOP.

Do not start training automatically.
