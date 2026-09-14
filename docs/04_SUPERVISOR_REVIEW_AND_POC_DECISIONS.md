# Supervisor Review of Code Audit and PoC Decisions

Date: 2026-09-14

Reviewed artifact: `docs/03_ENDLESS_SKYRL_CODE_AUDIT.md` at commit `5c8e55ea9cb959addbb36edba4b1265baa5a3d15`.

## 1. Review verdict

The first-stage code audit is **accepted** as a sufficient basis for the next implementation stage, with one explicit limitation: the Endless solution-artifact schema was verified from generator code, but real generated `solutions/*_summary.json` artifacts were not available in the audited checkout. The oracle-data path therefore remains code-supported but not yet empirically validated.

The audit successfully established the critical end-to-end boundaries needed for Terminal-RLSD:

- multi-turn action and observation tokens are flattened into one causal sequence;
- observations are kept in context but receive `loss_mask=0`;
- actor policy loss consumes `loss_mask`, so observations have zero effective actor gradient;
- GRPO outcome advantage is sequence/group-level and is broadcast to response-aligned token positions;
- the clean RLSD insertion boundary is after standard advantage generation and before the existing actor policy loss;
- RLSD official code performs teacher/student token scoring on the same sampled response and transforms the advantage before the existing PPO/GRPO objective;
- Endless does not pin SkyRL and its legacy launcher is incompatible with current SkyRL `main`.

## 2. Important correction discovered by the audit

The audited RLSD implementation at commit `aca313b978de4fb3a509ddf1831bf61fe597a2eb` uses a configurable interpolation coefficient `lambda`:

\[
r_t=(1-\lambda)+\lambda\,\operatorname{clip}(w_t,1-\epsilon_w,1+\epsilon_w)
\]

\[
\hat A_t=A_t\,r_t
\]

This differs from the earlier simplified project draft that implicitly assumed `lambda=1`. `docs/01_RLSD_TERMINAL_MIGRATION_V0.md` has been updated to match the audited implementation while noting that `lambda=1` recovers the earlier simplified expression.

## 3. PoC algorithm decision: use GRPO, not Endless default GAE

The audit found that Endless `train/confs/base.yaml` selects `advantage_estimator: gae` by default.

For the first faithful Terminal-RLSD PoC, the project will **explicitly use GRPO** instead of inheriting that default.

Reasons:

1. the audited RLSD simple path is directly defined on group-normalized GRPO advantages;
2. Endless has binary verifiable episode rewards and naturally supports multiple rollouts per task;
3. GRPO removes critic/value-learning behavior from the first causal comparison;
4. the baseline becomes clean: identical multi-turn GRPO versus the same GRPO pipeline plus RLSD credit redistribution.

Experiment naming must never call a GAE run “GRPO”. The exact configuration field names must be validated against the SkyRL commit actually pinned for the PoC.

## 4. PoC mask decision: `loss_mask` is the RLSD credit mask

SkyRL uses two conceptually different masks:

- `response_mask`: valid flattened response positions; includes environment observations;
- `loss_mask`: Agent-generated policy tokens only; environment observations are zero.

Terminal-RLSD must use `loss_mask` for:

- privileged-information delta statistics;
- RLSD evidence weights;
- clipped/interpolated reweighting;
- RLSD diagnostics.

The existing actor loss can continue using its current `loss_mask` reduction.

This preserves the design invariant:

> observation enters causal context, but never receives RLSD credit or actor policy gradient.

## 5. Teacher design decision for v0

For the first PoC, use the **same policy module** for a second no-grad privileged-context forward pass, rather than allocating an independent frozen teacher model.

Student:

\[
P_S(y_{k,j}|h_{k,j})
\]

Teacher:

\[
P_T(y_{k,j}|h_{k,j},c_{oracle})
\]

Hard invariant:

> Teacher and student score the exact same sampled Agent action tokens. Teacher does not generate a replacement trajectory and does not interact with the environment again.

Implementation should preserve exact response targets:

```text
teacher_target_response_ids == student_response_ids
```

Only the privileged prefix/context differs.

Why this is the v0 choice:

- no second model parameter copy;
- closest to the audited RLSD simple path;
- feasible for 4×4090 / 8×4090 PoC;
- isolates the research variable to privileged-context scoring rather than teacher synchronization.

## 6. Oracle-context decision

`c_oracle` for v0 is an **abstract solution guideline** derived from a verified successful Endless trajectory.

Do not use raw future command traces as the primary condition because direct command leakage can inflate teacher likelihood without measuring useful semantic credit.

Target data path:

```text
verified successful solution
    -> reviewed abstract guideline
    -> oracle_guideline metadata
    -> teacher-only prefix/context
```

The student prompt must not contain the guideline.

Before GPU training, at least three real Endless solution artifacts must be generated or retrieved and checked against the schema inferred in the audit.

## 7. SkyRL compatibility decision

The historical SkyRL commit `fc591709e31e215c0147db748cb03208bb1c9e8b` is only a **compatibility candidate**, not yet an approved pin.

The next implementation task must first smoke-test it against Endless and verify that the relevant historical code path still provides:

- the expected Endless imports/launcher interface;
- multi-turn observation masking equivalent to action-only `loss_mask`;
- GRPO estimator support;
- actor-loss boundary suitable for RLSD advantage transformation.

If those checks fail, implementation must stop and document the blocker. Do not silently patch the old stack or assume current-SkyRL semantics apply to the historical commit.

## 8. Minimal causal experiment

### Baseline

```text
Endless multi-turn environment
+ pinned SkyRL
+ GRPO
+ binary final verifier reward
```

### Treatment

Exactly the same stack, plus:

```text
same student rollout
+ oracle guideline teacher context
+ no-grad teacher scoring
+ action-only RLSD advantage transformation
```

Core equations on action tokens:

\[
\Delta_{i,k,j}=\operatorname{sg}[\log P_T-\log P_S]
\]

\[
w_{i,k,j}=\exp(\operatorname{sign}(A_i)\Delta_{i,k,j})
\]

\[
r_{i,k,j}=(1-\lambda)+\lambda\operatorname{clip}(w_{i,k,j},1-\epsilon_w,1+\epsilon_w)
\]

\[
\hat A_{i,k,j}=A_i r_{i,k,j}
\]

Existing SkyRL PPO/GRPO ratio, clipping, loss reduction and optimizer remain unchanged.

## 9. Required feature-flag behavior

Terminal-RLSD must be behind a default-off feature flag.

With the flag off:

- baseline rollout is unchanged;
- rewards are unchanged;
- GRPO advantages are unchanged;
- loss masks are unchanged;
- actor policy loss is numerically identical within normal deterministic tolerance.

This is a hard regression requirement.

## 10. Required diagnostics

Before any serious experiment, log at least:

- group reward mean/std;
- fraction of homogeneous all-success/all-failure groups;
- number/fraction of action tokens from `loss_mask`;
- `delta` mean / absolute mean on action tokens;
- evidence weight mean;
- low/high clip ratios;
- reweighted-advantage mean / absolute mean;
- teacher forward latency;
- peak GPU memory if available;
- percentage of samples missing oracle guideline.

These diagnostics are needed to distinguish an algorithmic failure from data/mask/teacher-context failures.

## 11. Stop conditions before full GPU RL

Do not start a full RL run until all are true:

1. a compatible SkyRL commit is pinned and smoke-tested;
2. one multi-turn mock/sample proves observation `loss_mask=0` on the actual pinned code path;
3. GRPO, not GAE, is confirmed in the active config;
4. RLSD-off reproduces baseline behavior;
5. teacher and student target response ids are exactly aligned;
6. RLSD transformation changes only action-token advantages;
7. at least three real solution artifacts are inspected;
8. at least one small end-to-end dry run completes without changing reward/verifier behavior.

## 12. Next stage

Execute `codex/02_TERMINAL_RLSD_MINIMAL_IMPLEMENTATION.md`.

The next stage is still a **minimal implementation + unit/smoke validation stage**, not the final comparative training experiment.