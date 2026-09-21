# CURRENT TASK — Formal v2.3 r1 Requalification Anomaly Triage

> Supervisor protocol:
> `docs/102_FORMAL_V23_R1_REQUALIFICATION_ANOMALY_TRIAGE.md`
>
> Protocol commit:
> `f95b4b25065a508a4e93d0dc60d5a54cbf1ef291`
>
> Parent repair/requalification protocol:
> `docs/101_FORMAL_V23_SHARED_RUNTIME_REPAIR_REQUALIFICATION.md`

## Trigger

The repaired-runtime 86/86 replay completed with:

- 81 `RUNTIME_QUALIFIED`
- 3 `RUNTIME_QUALIFICATION_FAILED`
- 2 `BLOCKED_EXTERNAL_VERIFIER_DEPENDENCY`

External-verifier blockers:

- ordered_index 137 — `task_000000_bd9b4fcf` — original blind primary candidate
- ordered_index 151 — `task_000000_ae44ef80` — original blind alternate candidate

Index 218 now passes under r1, so the repair is useful, but r1 is not yet valid
for final Phase-A freeze.

## Current counters

- model/Qwen calls: 0
- target-model reward rollouts: 0
- optimizer updates: 0
- critic calls: 0
- teacher forwards: 0
- formal evaluation trajectories: 0
- ordered_index 219+: NOT STARTED

## Execute

Read and execute exactly:

`docs/102_FORMAL_V23_R1_REQUALIFICATION_ANOMALY_TRIAGE.md`

Required work:

1. freeze/commit the stopped 86-row r1 replay evidence if not already committed;
2. diagnose the two blind external-verifier blockers;
3. run exactly 3 fresh identical r1 model-free qualifications for each blocker;
4. identify and compare the three repaired-runtime failures against pre-repair evidence;
5. emit one aggregate anomaly classification.

## Important boundary

This task is triage only.

Do NOT:

- modify r1 runtime/relay;
- continue to ordered_index 219+;
- replace either blind blocker;
- change blind membership;
- start H8/H16;
- call Qwen/model;
- start difficulty screening;
- train or update optimizer;
- call critic/teacher;
- evaluate;
- delete artifacts;
- kill existing processes;
- install public-network dependencies.

## Deliverables

Create/commit/push all deliverables required by protocol 102.

Then STOP.

The Supervisor will decide whether r2 repair, task-specific exclusion/replacement,
or further diagnosis is appropriate.
