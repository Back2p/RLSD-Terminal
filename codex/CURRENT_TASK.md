# CURRENT TASK — Formal v2.3 External Verifier Dependency Blocker Triage

> Supervisor protocol:
> `docs/100_FORMAL_V23_EXTERNAL_VERIFIER_BLOCKER_TRIAGE.md`
>
> Protocol commit:
> `845a3650a971b840b2b6589540f82931308a6f04`
>
> Parent Phase-A/H8-H16 protocol:
> `docs/99_FORMAL_V23_CLEAN_POOL_QUALIFICATION_H8_H16_PROTOCOL.md`

## Trigger

Phase A stopped correctly at:

- ordered_index: 218
- task_id: `task_000000_cfe02312`
- role: `TRAINING_SCREEN_PROPOSAL`
- status: `BLOCKED_EXTERNAL_VERIFIER_DEPENDENCY`

Current partial counts:

- 86 raw qualification rows;
- 82 `RUNTIME_QUALIFIED`;
- 3 candidate-specific failures;
- 1 external verifier dependency blocker;
- model/Qwen calls: 0;
- target-model reward rollouts: 0;
- optimizer updates: 0;
- critic calls: 0;
- teacher forwards: 0;
- formal evaluation trajectories: 0.

## Supervisor decision

Do NOT continue to ordered_index 219+.

Do NOT count index 218 as a task-specific failure yet.

Read and execute exactly:

`docs/100_FORMAL_V23_EXTERNAL_VERIFIER_BLOCKER_TRIAGE.md`

Classify the blocker as one of:

- task-specific unreproducible external dependency;
- shared runtime/relay omission;
- task-specific declared dependency with safe localization;
- unresolved.

## Forbidden

- Phase-A stream continuation;
- H8/H16 Phase B;
- Qwen/model inference;
- formal screening;
- training/optimizer;
- critic/teacher;
- evaluation;
- blind-task model calls;
- killing existing processes;
- deleting artifacts;
- arbitrary internet dependency installation;
- canonical task/verifier semantic modification.

## Deliverables

Create/commit/push the triage result and machine-readable evidence required by protocol 100.

Then STOP.

The Supervisor will decide whether to:
- exclude/replace this task,
- repair the shared relay/runtime and requalify,
- or authorize a task-local deterministic accommodation.
