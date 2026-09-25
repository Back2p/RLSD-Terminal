# CURRENT TASK — Let Batch-2 H8 Screening Run to Completion

> Batch-2 freeze commit:
> `762c965ac0d27865f0d876c76cd52c38a29d1e52`
>
> Reverse-verification commit:
> `43831098731c8270df791c7967a094239a6d4f2e`
>
> Governing protocol:
> `docs/131_FORMAL_V23_BATCH2_PRE_QWEN_FREEZE_AND_SCREEN.md`
>
> Master protocol:
> `docs/123_FORMAL_V23_END_TO_END_CONTROLLED_EXPERIMENT_PROTOCOL.md`

## Current execution state

Batch-2 pre-Qwen freeze is committed and independently reverse-verified.

Status:

`BATCH2_PRE_QWEN_FREEZE_COMMITTED_AND_VERIFIED`

Batch-2 H8 screening is ACTIVE.

Most recent execution checkpoint reported:

- canonical outcomes = 2 / 256
- target-model attempts = 2
- infrastructure failures/retries = 0 / 0
- current work began at rank129
- rank129 slots1-2 completed with reward0
- optimizer/critic/teacher/blind/formal evaluation = 0
- free disk ~= 1.499 TB

These are transient progress counts only. While the runner is active, the live
canonical rollout ledger and event ledger are authoritative.

## Startup note

One attempted launch used a Python environment without `skyrl_gym` and exited
before model inference.

It produced:

- no target-model request;
- no rollout;
- no canonical outcome;
- no retry-start event.

Therefore it does NOT increment:

- target-model attempts;
- infrastructure rollout failures;
- infrastructure retries;
- canonical outcomes.

The subsequent launch uses the same runtime08 Python/import path contract used
for Batch-1 and is the active scientific run.

## Execute

1. Let the currently healthy Batch-2 H8 screening runner continue uninterrupted
   to 256/256 canonical outcomes unless an existing hard STOP gate fires.
2. Do not restart the runner merely to synchronize documentation.
3. Never rerun an already-canonical key.
4. Never resample a valid reward=0 outcome.
5. Any new lifecycle/infrastructure failure must fail closed under the existing
   explicit exact-key retry policy.
6. At 256/256:
   - seal Batch-2;
   - reconcile canonical outcomes / attempts / infra failures / retries;
   - compute 32 task success counts and difficulty bands;
   - join to frozen family labels;
   - recompute cumulative Protocol-109 quantity + native-family diversity;
   - test balanced-subset constructibility;
   - commit/push the Batch-2 result.
7. If Protocol-109 remains unmet and cumulative screened tasks <256, continue
   the next deterministic +32 expansion automatically.
8. If all screening gates pass, continue Protocol-123:
   pool freeze -> DEV five-condition benchmark -> largest feasible N ->
   formal training.

## Historical counters before Batch-2

Cumulative Formal-v2.3 before the first Batch-2 Qwen request:

- canonical outcomes = 1024
- target-model attempts = 1026
- infrastructure failures/retries = 2 / 2

Add only live Batch-2 scientific rollout events to these totals.

## Still forbidden during active screening

- DEV benchmark
- formal training / optimizer
- critic / teacher
- blind/formal evaluation
- Terminal-Bench
- task/family/seed replacement
- outcome-driven protocol changes

Healthy screening requires no Supervisor round-trip.
