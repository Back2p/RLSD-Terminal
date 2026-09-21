# CURRENT TASK — Formal v2.3 Shared Runtime Repair + Single-Runtime Requalification

> Supervisor protocol:
> `docs/101_FORMAL_V23_SHARED_RUNTIME_REPAIR_REQUALIFICATION_PROTOCOL.md`
>
> Protocol commit:
> `9034bcbecf8e5704818d08742dc578598f3b7181`
>
> Accepted triage:
> `fa8c059f6d8efe9c95368cd28f100056896a7e2d`
>
> Parent Phase-A protocol:
> `docs/99_FORMAL_V23_CLEAN_POOL_QUALIFICATION_H8_H16_PROTOCOL.md`

## Accepted diagnosis

Index 218 is classified:

`SHARED_RUNTIME_RELAY_OMISSION`

Do NOT exclude it as a task-specific failure.

Accepted shared defects:

1. canonical verifier runs APT install of curl before the existing user-space
   Astral/uv relay can help;
2. qualifier fixed verifier timeout = 240 s while canonical task declares 300 s.

The previous 86 rows remain historical evidence only if the shared runtime is
changed. Final manifests must use one repaired runtime version.

## Execute

Read and execute exactly:

`docs/101_FORMAL_V23_SHARED_RUNTIME_REPAIR_REQUALIFICATION_PROTOCOL.md`

### Required sequence

1. implement a deterministic project-owned shared dependency-path repair;
2. honor task-declared verifier timeout (300 s here);
3. freeze/hash one repaired-runtime fingerprint;
4. positive-control task 218 plus at least one previously qualified task;
5. if controls pass, replay all 86 already-attempted identities under that
   exact repaired runtime;
6. if the repaired panel is healthy, resume deterministic Phase A from the next
   unattempted ordered candidate;
7. fill/freeze exactly:
   - 16 clean blind primary;
   - 8 clean blind alternates;
   - 96 clean training-screen candidates;
8. STOP for Supervisor review.

## Important

Replay the 3 previous candidate-specific failures too. Do not assume their
classification survives a shared runtime change.

Do not overwrite the pre-repair ledger.

All final membership evidence must come from the new repaired-runtime ledger.

## Still forbidden

- Qwen/model inference;
- H8/H16 model rollout;
- formal difficulty screening;
- training/optimizer;
- critic/teacher;
- formal evaluation;
- blind-task model calls;
- canonical task/verifier/reward edits;
- deletion of historical evidence;
- killing unrelated processes;
- uncontrolled system/global package installation.

Required counters remain zero for all model/training/evaluation activity.

## Deliverables

Create/commit/push all artifacts required by Protocol 101.

Then STOP.

Even after Phase A completes, do NOT start H8/H16 until the Supervisor reviews
the repaired single-runtime evidence.
