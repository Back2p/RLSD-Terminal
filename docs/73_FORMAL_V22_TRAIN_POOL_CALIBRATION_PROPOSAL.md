# Formal v2.2 Train-Pool Calibration Proposal

## Status

**Design-only proposal. Supervisor approval is required before any execution.**
This is a new protocol version, not an amendment to Formal v2.1. The v2.1
screening result remains closed and unchanged.

## Scientific question

Can we construct a reproducible, non-cherry-picked TermiGen training pool in
which Qwen3-8B under a validated terminal-agent scaffold produces enough
mixed-signal tasks to test the fixed primary estimand:

> `Hierarchical − Hindsight` after outcome-aware turn credit has been
> established?

The calibration protocol must first separate scaffold capability from task
difficulty. It must not use the calibration result to relabel v2.1 or to
select a v2.2 blind set after seeing confirmatory rewards.

## Options considered

### Option A — larger fixed model-screened window

Freeze a new untouched candidate window before any Qwen reward. Use the same
model, parser, sampling rule, timeout policy, and validated horizon; screen
every candidate exactly eight times; select the first six 2–6/8 qualifiers.

The v2.1 empirical mixture gives an exploratory qualifier probability of about
2.889%. At that rate, 48 candidates has only about a 0.25% chance of producing
at least six qualifiers, while a fixed 288-candidate window is roughly an
84.0% exploratory chance. The 288-candidate design would cost 2,304 Qwen
rollouts, about six times v2.1, plus structural SIF and evidence storage.

Advantages: simple, auditable, and preserves the original estimand.

Risks: it spends substantial compute on a potentially broken scaffold, and
screening-based task selection can still create a train-pool distribution
shift. Previous v2.1 outcomes may be used for this sample-size planning only,
not to pick individual v2.2 tasks.

### Option B — capability-aware task generation or curriculum

Use a model-free, preregistered generator/sampler to target task attributes
near a capability boundary. The generator is tuned only on a permanently
DEV-only pool and then frozen. A fresh confirmatory pool is materialized
deterministically; all candidates are processed under a fixed rule, and the
first six qualifiers are chosen without adaptive extension.

Advantages: directly addresses learning value and avoids spending almost all
screening budget on floor tasks.

Risks: higher researcher degrees of freedom, generator-induced distribution
shift, and a greater risk that task construction quietly encodes target-model
knowledge. The generator must therefore be frozen before confirmatory reward,
and the blind evaluation set must be identity-frozen before any target-model
reward screening.

### Option C — scaffold-horizon calibration first

Before any new confirmatory task screening, use only a fixed DEV-only panel to
compare the current four-turn scaffold with predeclared longer interaction
budgets, for example 4, 6, and 8 turns. Freeze parser, chat template,
observation formatting, input-capacity policy, timeout behavior, and seeds
before the DEV calls. Select the smallest horizon that passes a predeclared
action-validity and lifecycle criterion; if none passes, stop.

Advantages: directly tests the strongest v2.1 failure signal (invalid action
and horizon/scaffold behavior) before buying a larger screening window.

Risks: it adds an engineering/calibration phase and cannot be used to claim
that a longer horizon improves the RL algorithm. The DEV panel must never be
used as the v2.2 blind set.

## Recommended next protocol: C-first, then one fixed A window

I recommend a two-stage Formal v2.2 calibration protocol, with Option C as a
mandatory gate before Option A. This is one new preregistered protocol, not an
adaptive continuation of v2.1.

### Stage 0 — DEV scaffold gate

1. Freeze 12 permanently DEV-only tasks spanning the available public runtime
   families and exclude every task used in v1, Task 13, Task 14, Task 15,
   Task 16, and v2.1.
2. Freeze horizons `[4, 6, 8]`, one fixed Qwen3-8B checkpoint, sampling
   parameters, four rollout seeds per task/horizon, parser, chat template,
   input cap, timeouts, and teardown rules before the first DEV call.
3. Report action-validity fraction, invalid-action-turn fraction, turn usage,
   timeout frequency, and lifecycle failures. Do not choose the horizon by
   success reward.
4. Select the smallest horizon satisfying a preregistered engineering gate,
   proposed as: at least 80% rollout-level action validity, at most 20%
   invalid action turns, zero unowned-instance leakage, and zero unexplained
   lifecycle failures. If no horizon passes, stop as a scaffold gate failure.

### Stage 1 — fresh confirmatory identities and training-screen window

1. From the untouched TermiGen universe, first freeze 12 blind primary and 2
   blind alternate identities by deterministic structural ordering. No Qwen
   reward may be generated for those identities before this commit.
2. After the blind freeze, freeze one fixed window of **288** structurally
   qualified, non-blind candidates, excluding all prior project identities.
   Process all 288 with the Stage-0-selected horizon and exactly eight
   independent rollouts each.
3. Keep the qualifier rule at 2–6/8 and require six qualifiers. Take the first
   six by frozen rank. No adaptive extension, threshold change, task swap, or
   reward-conditioned resampling is allowed.
4. If fewer than six qualifiers are found, close v2.2 as
   `BLOCKED_TRAIN_POOL` again; do not start training.

### Stage 2 — eventual outcome-producing experiment

Only after Stage 1 passes and a separate preflight approval:

- freeze fresh train tasks, blind tasks, seeds, 20-update budget, analyzer,
  teacher guideline source, and checkpoint semantics;
- run only `Hindsight` and `Hindsight + RLSD token refinement`;
- preserve the primary estimand `Hierarchical − Hindsight`;
- evaluate only on the pre-frozen blind set after all training runs complete.

This proposal does not authorize Stage 2.

## Freeze and anti-contamination rules

The following must be committed before any target-model reward in Stage 1:

- source revision, ordered universe, exclusion manifest, and task-tree hashes;
- blind manifest and training-screen window;
- Stage-0-selected horizon and all runtime/scaffold parameters;
- rollout seed formula and sampling config;
- qualifier rule, stopping rule, and selection order;
- analysis script and primary endpoint;
- teacher-guideline provenance rules.

The 12+2 blind identities must be frozen before Qwen reward screening. DEV
tasks are permanently excluded. Formal v2.1 outcomes may inform only the
sample-size rationale above, never individual task identity selection.

## Cost and risks

Stage 0 costs 12 × 3 × 4 = 144 DEV rollouts. Stage 1 costs 288 × 8 = 2,304
screening rollouts, approximately six times v2.1. The larger window also
requires planning for roughly 288 task SIFs or an equivalent immutable
environment cache. The benefit is a predeclared feasibility probability under
the observed floor-heavy mixture; the cost is substantial and should be
approved only after the scaffold gate is justified.

The main residual risk is that action validity improves while reward remains
floor-heavy. That outcome would identify task difficulty as the remaining
blocker without conflating it with parser failure. Conversely, if validity
does not improve at horizon 8, no larger task window should be started.

## Decision requested

Supervisor review is requested for the C-first protocol design only. No model
call, task materialization, training, critic, teacher, guideline generation,
or blind evaluation is authorized by this document.
