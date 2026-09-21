# CURRENT TASK — Formal v2.3 Shared Runtime Repair + Single-Runtime Requalification

> Supervisor protocol:
> `docs/101_FORMAL_V23_SHARED_RUNTIME_REPAIR_REQUALIFICATION.md`
>
> Protocol commit:
> `4f19a8067fdeb48e68fd512761d5d0dbd957668f`
>
> Accepted triage:
> `fa8c059f6d8efe9c95368cd28f100056896a7e2d`
>
> Parent Phase-A protocol:
> `docs/99_FORMAL_V23_CLEAN_POOL_QUALIFICATION_H8_H16_PROTOCOL.md`

## Accepted diagnosis

`SHARED_RUNTIME_RELAY_OMISSION`

Index 218 is not a task-specific failure.

The shared verifier contract has two defects:

1. the relay does not deterministically satisfy the canonical
   `apt-get update` / `apt-get install -y curl` path before curl/uvx;
2. the qualifier hard-codes 240s instead of honoring task-declared
   `verifier.timeout_sec` (300s at index 218).

## Current state

Pre-repair Phase-A evidence:

- 86 raw rows;
- 82 historical `RUNTIME_QUALIFIED`;
- 3 candidate-specific failures;
- 1 shared dependency blocker at index 218;
- index 219+ untouched;
- model/Qwen calls: 0;
- target-model reward rollouts: 0;
- optimizer updates: 0;
- critic calls: 0;
- teacher forwards: 0;
- formal evaluation trajectories: 0.

## Execute

Read and execute exactly:

`docs/101_FORMAL_V23_SHARED_RUNTIME_REPAIR_REQUALIFICATION.md`

Required sequence:

1. implement one fail-closed, project-owned local apt-get relay contract;
2. make qualification honor each task's declared verifier timeout;
3. freeze/hash the repaired relay/runtime version;
4. pass the deterministic 8-task model-free repair gate;
5. replay all 86 pre-blocker candidates under that single repaired runtime;
6. if the single-runtime replay is healthy, resume deterministic qualification
   from ordered_index 219 using the exact same repaired runtime;
7. complete/freeze Phase A at:
   - 16 qualified blind primary,
   - 8 qualified blind alternates,
   - 96 qualified training-screen candidates.

## Important constraints

- preserve canonical task/verifier/reference-solution/SIF bytes;
- do not use live public APT transport;
- apt-get shim must be fail-closed for any unrecognized command;
- do not mix pre-repair and post-repair rows in final frozen manifests;
- re-run the 3 previously task-specific failures as part of the 86-row replay;
- any new shared/integrity/runtime blocker requires immediate STOP.

## Still forbidden

- H8/H16 Phase B;
- Qwen/model inference;
- formal difficulty screening;
- blind-task Qwen calls;
- GRPO/Hindsight/Hierarchical training;
- optimizer updates;
- critic/teacher;
- privileged guideline;
- formal evaluation;
- process killing;
- cleanup/deletion;
- system/global package modification.

## Deliverables

Create/commit/push everything required by protocol 101.

Then STOP.

Even if Phase A completes, do NOT start H8/H16 until Supervisor review.
