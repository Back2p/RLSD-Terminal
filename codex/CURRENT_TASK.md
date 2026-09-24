# CURRENT TASK — Commit Batch-1 Pre-Qwen Freeze, Then Run H8 Screening

> Supervisor protocol:
> `docs/122_FORMAL_V23_BATCH1_PRE_QWEN_FREEZE_AND_SCREEN_PROTOCOL.md`
>
> Protocol commit:
> `60608a3901c4b1a42f003f79f10b84348ba18eb0`

## Current Batch-1 qualification state

- ordered indices processed: 257..290
- SIF builds: 34 / 34 BUILD_PASS
- RUNTIME_QUALIFIED selected: 32
- exclusions: ordered_index 264 and 272
- retries for those exclusions: 0
- Batch-1 target-model calls: 0
- optimizer/critic/teacher/formal evaluation: 0
- GPU compute allocation: 0
- free space: ~1.507 TB

Excluded candidates remain excluded because their reference positive controls
failed.

## Next action

NO Qwen call yet.

First commit/push to `main` the completed Batch-1 pre-Qwen freeze:

- qualification manifest
- type/family manifest
- source-resolution manifest
- screening execution manifest
- qualification/build/exclusion ledgers
- staging/source/SIF integrity evidence
- runtime/relay/base-SIF identities
- pre-Qwen state summary

Then verify from GitHub main:

- selected task count = 32
- exclusions include exactly 264 and 272
- global screen ranks = 97..128
- seeds = 70768..71023
- family labels frozen with unchanged classifier
- source/SIF/hash gates PASS
- Batch-1 model calls = 0
- no blind overlap
- no Batch-0 overlap
- free space >=1.1 TB

## Counter discipline

Batch-local before Qwen:

- canonical outcomes = 0
- target-model attempts = 0

Cumulative Formal-v2.3 before Batch-1 Qwen:

- canonical outcomes = 768
- target-model attempts = 769
- infrastructure failures/retries = 1/1

Do not reset cumulative counters.

## Old Apptainer process

Read-only classify the reported legacy starter process before Qwen.

Do not kill it unless separately authorized.

If it does not conflict with current Batch-1 assets/GPU/runtime, leave it
untouched and proceed.

If it conflicts with Batch-1 execution, STOP for review.

## After successful GitHub freeze

Run Batch-1 H8 screening:

- 32 tasks x 8 = 256 valid outcomes
- ranks 97..128
- seeds 70768..71023
- exact Batch-0 Qwen/H8/sampling/runtime semantics

Then seal Batch-1 and recompute cumulative Protocol-109 quantity/diversity
gates.

Do not start training automatically.
