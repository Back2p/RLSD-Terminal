# CURRENT TASK — Formal v2.2 Endless 768-Key Difficulty Screening

> Supervisor authorization:
> `docs/90_FORMAL_V22_ENDLESS_DIFFICULTY_SCREENING_AUTHORIZATION.md`
>
> Authorization commit:
> `bbdcb77bc8cd1334616c882a92cf64c9506b0071`
>
> Reviewed Boundary A commit:
> `13eb0235300abe0e585fdd95314aa41435b6e563`
>
> Current authorization:
> **Execute the frozen 768-key Qwen3-8B training-screen difficulty calibration only.**
>
> Do NOT start optimizer training, Hindsight critic, RLSD teacher, privileged
> guideline generation, blind evaluation, or any formal Hindsight-vs-Hierarchical
> method comparison.

## Objective

Determine whether the frozen 96-task fresh Endless training-screen window
contains at least 16 RL-friendly tasks under the frozen Qwen3-8B scaffold.

Read and execute exactly:

`docs/90_FORMAL_V22_ENDLESS_DIFFICULTY_SCREENING_AUTHORIZATION.md`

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

## Completion gate

Process all 768 canonical keys before difficulty classification.

Then classify:

- 0/8 = currently too hard
- 1–6/8 = RL-friendly qualifier
- 7–8/8 = near ceiling

If >=16 qualifiers:
- take first 16 by frozen screen rank;
- final status `ENDLESS_TRAIN_POOL_READY_FOR_SUPERVISOR`.

If <16:
- final status `BLOCKED_ENDLESS_TRAIN_POOL`.

No window extension, threshold relaxation, or historical-task reuse.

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

Create/update exactly as authorized:

- `docs/evidence/formal_v22/endless_v22_difficulty_rollouts.jsonl`
- `docs/evidence/formal_v22/endless_v22_difficulty_summary.json`
- `docs/evidence/formal_v22/endless_v22_training_pool.json` only if gate passes
- `docs/90_FORMAL_V22_ENDLESS_DIFFICULTY_SCREENING_RESULT.md`

After commit/push, STOP for Supervisor review.

Do not start training automatically.
