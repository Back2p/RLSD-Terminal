# CURRENT TASK — Formal v2.3 Shared Runtime Repair + Single-Runtime Requalification

> Supervisor protocol:
> `docs/101_FORMAL_V23_SHARED_RUNTIME_REPAIR_AND_REQUALIFICATION.md`
>
> Protocol commit:
> `d9d30d286ee8c4b78841a60e950e8ccb4ae1eb3a`
>
> Blocker triage:
> `fa8c059f6d8efe9c95368cd28f100056896a7e2d`
>
> Parent clean-pool protocol:
> `docs/99_FORMAL_V23_CLEAN_POOL_QUALIFICATION_H8_H16_PROTOCOL.md`

## Supervisor decision

Accepted classification:

`SHARED_RUNTIME_RELAY_OMISSION`

Index 218 is NOT a task-specific failure.

The shared qualification runtime must be repaired and the already-attempted
panel replayed under one repaired runtime before the ordered stream continues.

## State at authorization

- ordered_index 218: blocked;
- ordered_index 219+: untouched;
- raw pre-repair rows: 86;
- previously qualified: 82;
- candidate-specific failures: 3;
- shared-runtime blockers: 1;
- model/Qwen calls: 0;
- target-model reward rollouts: 0;
- optimizer updates: 0;
- critic calls: 0;
- teacher forwards: 0;
- formal evaluation trajectories: 0.

## Execute

Read and execute exactly:

`docs/101_FORMAL_V23_SHARED_RUNTIME_REPAIR_AND_REQUALIFICATION.md`

### Step 1 — minimal shared-runtime repair

Repair only:

- deterministic verifier APT/curl dependency transport through a project-owned,
  local, fail-closed relay mechanism;
- verifier timeout handling so canonical `task.toml verifier.timeout_sec`
  overrides the shorter historical qualifier default.

Do not change canonical task/verifier/reference/reward bytes.

Freeze a repaired runtime ID and hashes.

### Step 2 — four-task model-free preflight

Use:

- index 218;
- lowest-ordered pre-repair qualified task;
- lower-median pre-repair qualified task;
- highest-ordered pre-repair qualified task.

Require 4/4 pristine=0, reference final=1, reset/teardown PASS and no public
network fallback.

### Step 3 — replay all 86 attempted candidates

Under one repaired runtime:

- all 82 prior qualified must remain qualified;
- index 218 must become qualified;
- all 3 prior candidate-specific failures must reproduce the same failure
  class/root-cause category.

Any mismatch => STOP.

### Step 4 — resume Phase A only after consistency gate

If the 86-row gate passes, resume from ordered_index 219 using the exact same
runtime and deterministic replacement rules until frozen model-free manifests
contain:

- 16 blind primary;
- 8 blind alternates;
- 96 training-screen candidates.

### Step 5 — Phase B only if Phase A completes

Then run the Protocol-99 10/10 DEV positive-control gate. Only if it passes may
the frozen 160-trajectory H8-vs-H16 DEV calibration run.

## Still forbidden

- formal training-screen Qwen screening;
- any blind-task Qwen call;
- GRPO/Hindsight/Hierarchical training;
- optimizer updates;
- critic/teacher;
- privileged guideline;
- formal evaluation;
- live-network qualification dependency;
- canonical task/verifier mutation;
- artifact deletion;
- killing unrelated/historical processes;
- system/global package installation.

## Deliverables

Create/commit/push all deliverables required by Protocol 101.

Then STOP.

Formal difficulty screening and all training remain unauthorized pending
Supervisor review.
