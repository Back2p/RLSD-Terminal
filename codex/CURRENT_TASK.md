# CURRENT TASK — Emergency Report-First N20 Training

> Report-first protocol:
> docs/153_EMERGENCY_REPORT_FIRST_N20_EXECUTION.md
>
> Protocol commit:
> aaf2955ff3e900d6372a432b10e02e3e227834dc

## Current authoritative state

The post-incident N20 fallback is ready.

Verified on GitHub main:

- deterministic N20 manifest frozen
- 20/20 original surviving SIF identities selected
- 20/20 model-free runtime qualification PASS
- source/SIF identity checks PASS
- pristine verifier / reference / final verifier / reset / teardown PASS
- N20 model calls = 0
- N20 optimizer updates = 0

Do NOT spend more report-critical time on exact N36 SIF recovery.

## Execute immediately

Prospectively freeze N20 arm order BEFORE any N20 model call:

1. GRPO
2. HINDSIGHT_RLSD
3. HINDSIGHT
4. PURE_RLSD

This order is chosen only for deadline survivability and is frozen before N20 outcomes.

Every arm must use:

- exact fresh Qwen3-8B initialization
- seed17
- exact same frozen N20 manifest/order
- H8
- 4 tasks/update
- 4 rollouts/task
- 5 updates
- 80 trajectories
- same runtime profile
- no outcome-based stopping

## Launch sequence

1. Materialize/freeze exact N20 configs for all four arms.
2. Verify all four configs differ only in method-specific credit settings.
3. Launch GRPO immediately.
4. After 5/5 updates:
   - preserve final export/checkpoint
   - compact metrics
   - wall time
   - loadability/identity smoke required for the final artifact
   - release superseded scratch safely
5. Immediately launch HINDSIGHT_RLSD.
6. Then HINDSIGHT.
7. Then PURE_RLSD.

Do not wait for Supervisor between arms.

## Minimum report checkpoint

As soon as GRPO + HINDSIGHT_RLSD are complete:

- generate a compact same-N20 baseline-vs-full-method result table
- generate basic training curves
- record mechanism diagnostics
- keep remaining two arms running

This is the minimum valid Monday result if the deadline arrives before all four arms finish.

## Full desired report

If all four complete, generate the controlled four-arm N20 table:

- GRPO
- PURE_RLSD
- HINDSIGHT
- HINDSIGHT_RLSD

All values must come from the SAME N20 environment/seed/budget.

## Parallel CPU-only report preparation

While GPU training runs, prepare:

- design diagram
- method definitions
- method-gate status table
- storage/SIF incident + controlled N20 recovery timeline
- N20 family/task summary
- result placeholders

Do not block GPU training for formatting.

## Already reportable evidence

Preserve/report accurately:

- all four method mechanisms have passed their engineering/method gate path
- HINDSIGHT strict critic validity was repaired
- HINDSIGHT_RLSD joint turn-credit + RLSD mechanism validated
- pre-incident N36 GRPO and PURE_RLSD completed 9/9 updates
- those N36 endpoints are NOT mixed into N20 primary comparison
- storage incident invalidated continuation of original N36 common environment
- N20 was selected only from surviving original SIF identities without reward-based selection
- N20 20/20 model-free runtime qualification PASS

## Hard prohibitions before report

Do NOT run:

- DEV6
- blind
- Terminal-Bench
- Batch3
- extra seeds
- further N36 SIF recovery
- further storage cleanup
- nonessential evidence polishing

Only a hard scientific/runtime blocker may interrupt N20 training.

If only two N20 arms finish by report time:
label result PRELIMINARY N20 BASELINE-VS-HIERARCHICAL RESULT.

If three finish:
show only those three same-N20 arms and mark fourth incomplete.

If four finish:
show complete four-arm controlled table.

Never fabricate or mix N36 and N20 endpoints in the same controlled comparison.
