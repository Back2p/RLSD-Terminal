# CURRENT TASK — Formal v2.2 Endless Fresh Pool Scale-Up + Difficulty Calibration

> Supervisor protocol freeze:
> `docs/87_FORMAL_V22_ENDLESS_SCALE_AND_DIFFICULTY_FREEZE.md`
>
> Freeze commit:
> `daba594dee3519d70cc8cfbfe2607d8537f191e8`
>
> Parent runtime evidence:
> `10a0aa4834cb1df5dc4dfb9a6cb00afdf2a4ea10`
>
> Current authorization:
> **Endless fresh-pool expansion and Qwen difficulty screening only.**
>
> Do NOT start optimizer training, Hindsight critic, RLSD teacher, privileged
> guideline generation, or formal blind evaluation.

## Objective

Build a fresh, runtime-qualified Endless pool and determine whether it contains
enough RL-friendly tasks to support the later formal comparison:

`Hierarchical - Hindsight`

The scientific blocker is now task-distribution readiness, not scaffold
readiness.

## Execute the frozen protocol exactly

Read and follow:

`docs/87_FORMAL_V22_ENDLESS_SCALE_AND_DIFFICULTY_FREEZE.md`

Key frozen requirements:

1. Use the pinned Endless source and HF revision.
2. Exclude all historical/DEV/canary/previously screened identities.
3. Build a deterministic source ordering before outcomes.
4. Model-free runtime-qualify tasks until exactly 120 fresh qualified tasks are obtained.
5. Freeze splits BEFORE any Qwen screening:
   - 16 blind primary
   - 8 blind alternates
   - 96 training-screen tasks
6. Blind/alternate tasks receive zero target-model screening.
7. Screen all 96 training candidates with exactly 8 independent Qwen3-8B rollouts each:
   - Thinking ON
   - G=4096
   - max_input_length=36608
   - horizon=4
   - frozen dual stop/parser/sampling
   - total canonical outcomes = 768
8. No 1–2 rollout shortcut and no 0/4 early discard.
9. RL-friendly qualifier = successes `1–6/8`.
10. Process all 96 tasks; no early stop.
11. Pool gate:
    - >=16 qualifiers → select first 16 by frozen order;
    - <16 → `BLOCKED_ENDLESS_TRAIN_POOL`;
    - no window extension or threshold relaxation.
12. Use 8×4090 when safe under the pinned topology; do not artificially limit to 4 GPUs merely to save resources.
13. Preserve append-only evidence and exact recovery semantics.
14. Training/critic/teacher/formal evaluation counters remain zero.

## Mandatory Boundary A

Before the FIRST new Qwen screening request, commit/push all of:

- exclusion manifest;
- ordered-universe evidence;
- 120 runtime-qualified manifest;
- formal split;
- screening runner/config;
- seed formula;
- 8-rollout qualification rule;
- integrity/recovery contract.

Then and only then may screening begin.

## Mandatory Boundary B

After all 768 canonical screening outcomes:

- create result report and evidence;
- compute per-task 0/8..8/8 distribution;
- count RL-friendly qualifiers;
- create training-pool artifact only if gate passes;
- commit/push;
- STOP for Supervisor review.

Do not launch one-step optimizer preflight or training automatically.

## Final statuses

Allowed:

- `ENDLESS_TRAIN_POOL_READY_FOR_SUPERVISOR`
- `BLOCKED_ENDLESS_TRAIN_POOL`
- `BLOCKED_ENDLESS_RUNTIME_SCALE`
- `BLOCKED_ENDLESS_INFRA`
- `BLOCKED_ENDLESS_INTEGRITY`
- `BLOCKED_ENDLESS_STORAGE`
