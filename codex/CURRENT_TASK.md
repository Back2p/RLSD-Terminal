# CURRENT TASK — Formal v2.2 Endless Fresh Pool Scale-Up + Difficulty Calibration

> Supervisor protocol freeze:
> `docs/87_FORMAL_V22_ENDLESS_SCALE_AND_DIFFICULTY_FREEZE.md`
>
> Recovery amendment:
> `docs/88_FORMAL_V22_EXTERNAL_VERIFIER_RECOVERY_POLICY.md`
>
> Freeze commit:
> `daba594dee3519d70cc8cfbfe2607d8537f191e8`
>
> Recovery policy commit:
> `b9f092bd644fc1d1cae6fc0238b3008faf156757`
>
> Current authorization:
> **Endless fresh-pool expansion and runtime qualification only.**
>
> Do NOT start optimizer training, Hindsight critic, RLSD teacher, privileged
> guideline generation, reward screening, or formal blind evaluation.

## Objective

Build a fresh, runtime-qualified Endless pool and determine whether it contains
enough RL-friendly tasks to support the later formal comparison:

`Hierarchical - Hindsight`

## Known recovery handling

Read and follow:

`docs/88_FORMAL_V22_EXTERNAL_VERIFIER_RECOVERY_POLICY.md`

When encountering:

`BLOCKED_EXTERNAL_VERIFIER_DEPENDENCY`

with unchanged task/source/SIF/runtime/verifier identity:

- automatically execute exactly one bounded recovery;
- rerun only the final verifier stage;
- preserve original timeout evidence;
- append recovery evidence.

Recovery PASS:
- transition to `RUNTIME_QUALIFIED`.

Recovery FAIL:
- remain blocked and stop for Supervisor review.

No task patching, verifier modification, dependency modification, or infinite retry.

## Execute the frozen protocol exactly

Read and follow:

`docs/87_FORMAL_V22_ENDLESS_SCALE_AND_DIFFICULTY_FREEZE.md`

Key frozen requirements:

1. Use the pinned Endless source and HF revision.
2. Exclude all historical/DEV/canary/previously screened identities.
3. Build a deterministic source ordering before outcomes.
4. Model-free runtime-qualify tasks until exactly 120 fresh qualified tasks are obtained.
5. Freeze splits BEFORE any Qwen screening.
6. No Qwen, reward screening, critic, teacher, training, or evaluation during runtime qualification.
7. Preserve append-only evidence and exact recovery semantics.

Continue until:

`120/120 runtime-qualified`

Then stop at Boundary A for Supervisor review.

## Forbidden

Do not:

- start Qwen inference;
- start reward screening;
- start optimizer updates;
- start Hindsight critic;
- start RLSD teacher;
- modify frozen thresholds;
- skip blocked tasks without evidence.

## Final statuses

Allowed:

- `ENDLESS_TRAIN_POOL_READY_FOR_SUPERVISOR`
- `BLOCKED_ENDLESS_TRAIN_POOL`
- `BLOCKED_ENDLESS_RUNTIME_SCALE`
- `BLOCKED_ENDLESS_INFRA`
- `BLOCKED_ENDLESS_INTEGRITY`
- `BLOCKED_ENDLESS_STORAGE`
