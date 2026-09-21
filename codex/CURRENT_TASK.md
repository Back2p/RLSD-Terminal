# CURRENT TASK — Meeting 108/109 Clean Training Pool Protocol Rebuild

> Supervisor protocol:
> `docs/96_MEETING_108_109_CLEAN_POOL_PROTOCOL_REBUILD.md`
>
> Protocol commit:
> `2569046d03c5e2d0dc60e53fee41616a10c396cb`
>
> Parent runtime repair:
> `e0d67d24a43fc3ea01de5da78ba77996a1038c68`
>
> Positive-control status:
> `POSITIVE_CONTROL_RUNTIME_REPAIRED_8_OF_8_PASS`

## Supersession

This task supersedes the execution authorization in:

`docs/95_FORMAL_V22_HORIZON_4_VS_8_DEV_CALIBRATION.md`

Protocol 95 remains historical evidence and MUST NOT be deleted.

Do NOT run H4-vs-H8.

The meeting decision is to rebuild a clean, auditable train/eval protocol before any new model screening or training.

## Current state

- Endless runtime pool: 120/120 qualified.
- Repaired model-free positive control: 8/8 reward=1.
- Previous 144 Formal-v2.2 Qwen screening outcomes: `INVALIDATED_BY_POSITIVE_CONTROL_FAILURE`.
- Remaining 624 old screening rows: NOT RESUMED.
- Formal training: NOT STARTED.
- Critic: 0.
- Teacher: 0.
- Formal evaluation: 0.

## Execute

Read and execute exactly:

`docs/96_MEETING_108_109_CLEAN_POOL_PROTOCOL_REBUILD.md`

This is a protocol/inventory task only.

Required work:

1. build the complete task provenance / contamination ledger;
2. propose a deterministic DEV-only task manifest;
3. freeze/propose clean blind-eval candidates before any future Qwen difficulty screening;
4. propose the remaining training-screen candidate manifest;
5. draft the paired H8-vs-H16 DEV calibration protocol;
6. draft the same-task/same-init/same-budget controlled-training manifest;
7. perform a READ-ONLY current storage inventory and propose retain/delete classifications;
8. list unresolved Supervisor decisions.

## Research direction

The method hierarchy under consideration is:

`trajectory outcome -> turn credit -> token refinement`

Candidate later arms:

- GRPO / trajectory-level outcome credit;
- Hindsight / turn-level credit;
- Hierarchical / turn-level credit + RLSD action-token refinement.

These arms and their primary/secondary comparisons are NOT frozen by this task.

## Key contamination rules

- Never revive the old 144 invalidated rewards.
- Never resume the old 624 screening rows.
- Previously exposed task identities may not enter the new clean blind set.
- Blind identities must be frozen before any new model-based difficulty screening.
- Do not choose a formal task based on its invalidated historical reward.

## Horizon rule

- H=4 is no longer a candidate formal screening horizon.
- H=16 is the candidate Endless interaction envelope from the meeting handoff.
- H8-vs-H16 may be prepared as a DEV-only paired calibration.
- NO H8/H16 model rollout is authorized yet.

## Forbidden

- H4/H8 rollout;
- H8/H16 rollout;
- any new Qwen formal screening;
- any blind-task model call;
- GRPO/Hindsight/Hierarchical training;
- optimizer updates;
- critic;
- teacher;
- privileged guideline;
- formal evaluation;
- deletion of any file/checkpoint/model/cache/SIF/trajectory;
- system/global runtime modification.

## Deliverables

Create/commit/push all deliverables required by protocol 96.

Then STOP.

No model rollout, screening, training, evaluation, or deletion is authorized until Supervisor review and a new CURRENT_TASK.
