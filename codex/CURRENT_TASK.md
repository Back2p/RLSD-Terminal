# CURRENT TASK — Formal v2.3 Clean-Pool Qualification + DEV H8/H16 Calibration

> Supervisor protocol:
> `docs/99_FORMAL_V23_CLEAN_POOL_QUALIFICATION_H8_H16_PROTOCOL.md`
>
> Protocol commit:
> `81f53c992022cb944bb4c7a20b7f1564de2122dc`
>
> Clean-pool rebuild:
> `336df6a77f432f04fa8a4bec27a04c653ff90dc4`
>
> Live read-only storage audit:
> `20cd21b108ceadb3a7dc73ee58d1d4cbe7c5db48`
>
> Parent runtime repair:
> `e0d67d24a43fc3ea01de5da78ba77996a1038c68`

## Supervisor review

Protocol-96 rebuild is accepted:

`CLEAN_POOL_REBUILD_PROTOCOL_GATE_PASS`

The old H4/H8 protocol remains historical evidence only and is not authorized.

## Current state

- ordered Endless universe: 2,434 tasks;
- clean-boundary candidates after conservative exclusions: 2,298;
- DEV-only already-exposed qualified tasks: 10;
- proposed clean blind: 16 primary + 8 alternates;
- proposed training-screen candidates: 96;
- previous 144 Formal-v2.2 outcomes: INVALIDATED;
- remaining old 624 screening rows: NOT RESUMED;
- formal screening: 0 new calls;
- formal training: 0;
- critic: 0;
- teacher: 0;
- formal evaluation: 0.

Current server audit:

- GPUs: 8 x RTX 4090, idle at audit time;
- current Qwen/vLLM/Ray/training/screening workloads: 0;
- storage is sufficient for this bounded gate;
- 47 old Apptainer processes exist and MUST NOT be killed in this task.

## Execute

Read and execute exactly:

`docs/99_FORMAL_V23_CLEAN_POOL_QUALIFICATION_H8_H16_PROTOCOL.md`

The task has two bounded phases.

### Phase A — model-free clean-pool qualification

- qualify/freeze clean blind primary 16 + alternates 8;
- qualify/freeze exactly 96 training-screen candidates;
- use only the deterministic replacement rule defined in protocol 99;
- no Qwen calls on blind or training candidates.

### Phase B — DEV-only H8 vs H16 calibration

Use exactly the 10 already-exposed DEV identities.

Pre-model gate:

- 10/10 pristine reward=0;
- reference solution succeeds;
- final reward=1;
- reset/teardown PASS.

If the gate passes:

- H8 vs H16;
- 8 paired rollout slots/task;
- exactly 160 Qwen3-8B DEV trajectories;
- paired seeds 62000..62079;
- same Formal-v2.2 generation/runtime contract except horizon;
- no adaptive resampling.

## Still forbidden

- old 624 screening resume;
- reviving old 144 rewards;
- formal Qwen difficulty screening;
- any blind-task Qwen call;
- GRPO/Hindsight/Hierarchical training;
- optimizer updates;
- critic;
- teacher;
- privileged guideline;
- formal evaluation;
- deleting files/checkpoints/models/SIFs/caches/trajectories;
- killing existing Apptainer or unrelated processes;
- system/global runtime modification.

## Deliverables

Create/commit/push all deliverables required by protocol 99.

Then STOP.

Even if H16 is clearly supported, do NOT start formal difficulty screening.
The Supervisor must first freeze the formal horizon and difficulty-selection rule.
