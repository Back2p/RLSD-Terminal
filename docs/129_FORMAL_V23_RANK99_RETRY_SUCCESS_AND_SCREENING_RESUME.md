# Formal v2.3 — Rank99 Retry Success and Screening Resume State Sync

Date: 2026-09-25

## Scope

This document only synchronizes execution state after the already-authorized
rank99 lifecycle repair/retry.

It does NOT change any scientific setting, task, seed, model, horizon, sampling,
reward, parser, verifier, family label, difficulty band, or training protocol.

## Verified repair state

GitHub main contains repair commit:

`2b73e4354e9a924c05897236c78c4de63b87640a`

That commit contains:

- the host/runtime lifecycle repair;
- real-Apptainer regression evidence;
- incident result document;
- generic fail-closed retry protection;
- exact retry authorization machinery.

Root cause remains:

`SHARED_RUNTIME_APPTAINER_STREAM_LIFECYCLE_GAP`

The scientific task and frozen SIF were not changed.

## Authorized retry outcome

The one authorized same-task/same-seed retry for:

- screen rank 99
- slot 1
- task `task_000000_f624c286`
- seed 70784

completed successfully and produced a canonical outcome.

Therefore the incident is no longer an active blocker.

The original failed attempt remains preserved as infrastructure evidence and
must not be deleted or rewritten.

The successful retry is an infrastructure retry of the same frozen key, not a
new sample.

## Screening resume

Batch-1 H8 screening is authorized to continue in frozen key order from the
live ledger.

Do not restart already-canonical keys.

Do not resample valid reward=0 outcomes.

The live canonical/event ledgers are authoritative for rapidly changing
progress counts; CURRENT_TASK should not freeze transient per-slot counts while
the runner is active.

At the most recent observed checkpoint supplied to the Supervisor:

- at least 23 / 256 Batch-1 canonical outcomes were sealed;
- rank99 slot1 through slot7 were canonical;
- rank99 slot8 was in progress;
- Batch-1 had one infrastructure failure and one exact retry;
- no further lifecycle failure had occurred;
- optimizer/critic/teacher/blind/formal-evaluation counters remained zero.

These counts are a state checkpoint only, not a substitute for the final
Batch-1 seal.

## Counter semantics

The pre-inference startup failure caused by a missing PYTHONPATH is an
engineering launch failure before model inference.

It does NOT increment:

- target-model attempts;
- infrastructure rollout failures;
- canonical outcomes;
- retry count.

For screening counters, continue to derive from:

1. canonical rollout ledger;
2. target-model failure/retry event ledger;
3. durable exact-retry-start events.

Do not use stale summary fields if they disagree with these ledgers.

## Next actions

1. Let the currently running Batch-1 screening continue uninterrupted.
2. On Batch-1 completion, seal exactly 256 canonical keys and reconcile:
   - canonical outcomes;
   - target-model attempts;
   - infra failures;
   - infra retries;
   - per-task 0..8 success counts;
   - difficulty bands;
   - family distribution.
3. Commit the retry/resume evidence and completed Batch-1 seal.
4. Recompute cumulative Protocol-109 quantity/diversity gates.
5. If gates remain unmet, continue the already-frozen deterministic +32
   expansion chain.
6. If gates pass, continue Protocol-123:
   CORE_MIXED pool -> DEV benchmark -> N selection -> formal training.

## Stop conditions

Stop only for an existing hard gate:

- another unresolved infrastructure/lifecycle failure;
- scientific identity/hash mismatch;
- blind leakage;
- storage below the frozen threshold;
- repeated exact retry failure;
- any change requiring an outcome-dependent scientific decision.

Otherwise do not pause the healthy screening runner merely to synchronize
documentation.
