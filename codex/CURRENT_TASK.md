# CURRENT TASK — Formal v2.2 Endless Boundary A Finalization

> Supervisor task document:
> `docs/89_FORMAL_V22_ENDLESS_BOUNDARY_A_FINALIZATION.md`
>
> Task commit:
> `ea9cea6a47b8272a6f0b54b18f16d17d2afdd174`
>
> Parent protocol:
> `docs/87_FORMAL_V22_ENDLESS_SCALE_AND_DIFFICULTY_FREEZE.md`
>
> Recovery policy:
> `docs/88_FORMAL_V22_EXTERNAL_VERIFIER_RECOVERY_POLICY.md`
>
> Current runtime result:
> - 120/120 fresh Endless tasks runtime-qualified;
> - processing reached ordered index 128;
> - no unresolved generic infrastructure blocker;
> - Qwen/screening/training/critic/teacher/evaluation remain zero.
>
> Current authorization:
> **Boundary A finalization only.**
>
> Do NOT start Qwen screening in this task.

## Objective

Freeze and audit the exact fresh Endless experimental asset before any
target-model difficulty screening.

Read and execute exactly:

`docs/89_FORMAL_V22_ENDLESS_BOUNDARY_A_FINALIZATION.md`

## Required actions

1. Freeze the exact 120 qualified identities in qualified-rank order.
2. Reconcile all ordered indices 1..128, including failures and recoveries.
3. Run the leakage gate against historical pilot, DEV, canary, prior-screened,
   prior-evaluated, and explicitly excluded identities.
4. If leakage is zero, freeze:
   - ranks 1–16 = blind primary;
   - ranks 17–24 = blind alternates;
   - ranks 25–120 = 96-task training screen.
5. Generate the complete 768-key Qwen screening execution manifest without
   making any model call.
6. Run model-free screening-runner/integrity tests.
7. Record resource/topology preflight.
8. Create the Boundary A report and commit/push all evidence.
9. STOP for Supervisor review.

## Critical prohibition

Even if all Boundary A checks PASS:

- Qwen screening requests must remain 0;
- reward screening rollouts must remain 0;
- optimizer updates must remain 0;
- Hindsight critic calls must remain 0;
- RLSD teacher forwards must remain 0;
- blind model calls must remain 0;
- formal evaluation trajectories must remain 0.

Do not begin the 768-rollout screen until a new Supervisor authorization commit
is issued.

## Allowed final status

- `BOUNDARY_A_FROZEN_AWAITING_SUPERVISOR`
- `BLOCKED_ENDLESS_INTEGRITY`
- `BLOCKED_ENDLESS_BOUNDARY_A`
- `BLOCKED_ENDLESS_STORAGE`
