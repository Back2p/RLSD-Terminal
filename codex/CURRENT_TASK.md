# CURRENT TASK — Repair Screening Lifecycle Blocker and Resume Exact Key

> Supervisor protocol:
> `docs/116_FORMAL_V23_STDIO_LIFECYCLE_REPAIR_PROTOCOL.md`
>
> Protocol commit:
> `9847c1aa99f700fc76fc3a7482bb59bbc48041fc`

## Status

Formal main training remains CLOSED.

Screening is PAUSED after 24 canonical outcomes.

Preserve:

- rank 1: 2/8
- rank 2: 0/8
- rank 3: 0/8
- all 24 canonical rows unchanged

Blocked key:

- rank 4
- slot 1
- same frozen task/seed only

## Root cause

A background student process such as:

`python3 -m http.server ... &`

inherits the Apptainer exec stdout/stderr pipe. The foreground shell exits, but
host-side capture never receives EOF and the 330-second outer lifecycle
watchdog fires.

This is an adapter lifecycle blocker, not reward=0 and not a task failure.

## Execute

1. Freeze incident evidence and exact counters.
2. Repair project-owned adapter output/lifecycle plumbing only.
3. Do NOT rewrite student commands.
4. Add and pass model-free regression tests:
   - foreground stdout/stderr/rc equivalence
   - background HTTP service persists and next turn reaches it
   - background writer cannot hold host pipe
   - inner timeout preserved
   - verifier isolation/persistence/teardown preserved
5. Freeze the repair commit.
6. Perform exactly ONE infra retry of rank4/slot1 with the SAME task and SAME
   seed.
7. If successful, resume from rank4/slot2 in the frozen order.
8. Continue the initial 96-task H8 screening.
9. STOP according to Protocol 114/116 gates.

## Counter requirement

Track separately:

- canonical_valid_outcomes
- target_model_call_attempts
- infrastructure_failed_attempts
- infrastructure_retries

Do not equate model-call attempts with canonical row count after this incident.

## Forbidden

- second retry of rank4/slot1
- task/seed replacement
- completed-key reruns
- parser/reward/verifier/prompt/sampling changes
- formal training
- DEV training benchmark
- blind model calls
- H16 screening
- fourway deletion
- AgentWorld changes

If exact retry fails again for infra:

`FORMAL_SCREEN_INFRA_BLOCKED`

Then STOP.
