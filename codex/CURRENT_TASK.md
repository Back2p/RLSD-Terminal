# CURRENT TASK — Continue Batch-1 Screening, Then Resume End-to-End Chain

> Rank99 resume state:
> `docs/129_FORMAL_V23_RANK99_RETRY_SUCCESS_AND_SCREENING_RESUME.md`
>
> Resume-state commit:
> `277f33da8fad07019ebf3ecdcebd849a280cf35e`
>
> Lifecycle repair commit:
> `2b73e4354e9a924c05897236c78c4de63b87640a`
>
> Master protocol:
> `docs/123_FORMAL_V23_END_TO_END_CONTROLLED_EXPERIMENT_PROTOCOL.md`

## Current execution state

The rank99 lifecycle incident is resolved.

The one authorized same-task/same-seed retry for rank99/slot1 succeeded and
produced a canonical outcome.

Batch-1 H8 screening has resumed and is currently active.

Do not stop or restart the healthy runner merely to update documentation.

## Authority for live progress

While screening is active, use the live immutable:

- canonical rollout ledger;
- target-model lifecycle/failure event ledger;
- exact-retry-start/authorization events;

as the authoritative source for counters.

Do not treat a stale derived summary or an older CURRENT_TASK count as
authoritative.

The most recent Supervisor checkpoint observed at least 23/256 canonical
Batch-1 outcomes with rank99/slot8 in progress; counts may already be higher.

## Counter rules

The rank99 original lifecycle event remains:

- one infrastructure failed target-model attempt;
- no canonical outcome for that original failed attempt.

The exact retry remains:

- one infrastructure retry;
- one canonical outcome on success.

The earlier missing-PYTHONPATH launch failure occurred before model inference
and does NOT count as a target-model attempt, infrastructure rollout failure,
canonical outcome, or retry.

## Execute

1. Continue Batch-1 screening in exact frozen key order until 256/256 canonical
   outcomes are sealed or an existing hard STOP gate fires.
2. Never rerun an already-canonical key.
3. Never resample a valid reward=0 outcome.
4. If a new lifecycle/infrastructure failure occurs, stop under the generic
   fail-closed retry policy; do not silently retry.
5. At 256/256:
   - seal Batch-1;
   - reconcile canonical outcomes, target-model attempts, infra failures,
     infra retries;
   - compute all 32 task success counts/difficulty bands;
   - recompute cumulative CORE_MIXED quantity and family diversity;
   - commit/push the completed Batch-1 result.
6. If Protocol-109 gates remain unmet, continue deterministic +32 expansion
   under Protocol-118.
7. If screening gates pass, continue Protocol-123 automatically:
   CORE_MIXED pool -> DEV five-condition benchmark -> largest feasible N ->
   12 formal training runs -> blind evaluation -> final figures/report.

## Still forbidden during active screening

- formal training / optimizer updates
- DEV benchmark
- critic / teacher
- blind evaluation
- Terminal-Bench
- task/family/seed replacement
- outcome-driven protocol changes

Healthy deterministic progression does not require another Supervisor
round-trip.
