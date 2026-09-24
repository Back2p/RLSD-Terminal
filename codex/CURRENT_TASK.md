# CURRENT TASK — Diagnose and Repair Batch-1 Rank99 Lifecycle Blocker

> Incident protocol:
> `docs/127_FORMAL_V23_BATCH1_RANK99_BACKGROUND_LIFECYCLE_INCIDENT.md`
>
> Incident protocol commit:
> `417b87d726bb56d18d025c8c1ae09ba1f5925547`

## Current stop state

Batch-1 screening is STOPPED.

Authoritative local Batch-1 counters:

- canonical_valid_outcomes = 16
- target_model_call_attempts = 17
- infrastructure_failed_attempts = 1
- infrastructure_retries = 0

Current completed ranks:

- rank97 = 0/8 => FLOOR
- rank98 = 5/8 => CORE_MIXED

Blocked key:

- rank99
- slot1
- ordered_index259
- task_id `task_000000_f624c286`
- seed70784
- 26-token model output already consumed
- command: `sudo python3 /home/user/repo_api.py &> /dev/null &`
- failure: host-side OuterLifecycleTimeoutError
- no canonical outcome

Cumulative Formal-v2.3 counters:

- canonical = 784
- attempts = 786
- infra failures = 2
- infra retries = 1

The existing derived summary is stale and must not be used as authoritative
counter evidence.

## Immediate action

NO Qwen calls.

1. Preserve/hash the current failure event, model-output journal, canonical
   ledger, and stale summary.
2. Recompute a derived incident summary from ledger + events:
   Batch-1 = 16 canonical / 17 attempts / 1 infra failure / 0 retries.
3. Run the exact model-free real-Apptainer reproducer matrix from Protocol 127
   on the frozen rank99 SIF/runtime.
4. Classify:
   - shared lifecycle gap;
   - task-program lifecycle review;
   - or nonreproducible.
5. If shared lifecycle gap:
   - implement host/runtime-only repair;
   - do NOT rewrite student commands;
   - add real-Apptainer server regressions;
   - patch screening runner so any unresolved failed key hard-stops unless an
     explicit per-key retry authorization exists.
6. Commit/push incident evidence, root cause, repair, tests, and retry-safety
   patch to GitHub main.
7. Verify the repair from GitHub main.
8. Only then append explicit
   `APPROVED_EXACT_INFRA_RETRY_AFTER_LIFECYCLE_REPAIR`
   for rank99/slot1/seed70784.
9. Execute exactly ONE same-task/same-seed retry.
10. If retry succeeds, continue rank99/slot2 onward.
11. If retry fails, STOP:
    `FORMAL_SCREEN_INFRA_BLOCKED_RANK99_SLOT1`

## Non-negotiable

Do not:

- mark this as reward=0;
- exclude/replace rank99;
- resample seed/task;
- silently retry because key is absent from canonical ledger;
- proceed to later screening keys before incident resolution;
- start training/DEV/blind/Terminal-Bench.

