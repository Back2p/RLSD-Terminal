# Formal v2.2 Train-Pool Calibration Proposal

## Status

**Design-only proposal. Supervisor approval is required before any execution.**
This is a new protocol version, not an amendment to Formal v2.1. The v2.1
screening result remains closed as `BLOCKED_TRAIN_POOL`.

Current task status: `V22_PROTOCOL_REFINED_PENDING_SUPERVISOR_APPROVAL`.

## Scientific question

Can we construct a reproducible, non-cherry-picked TermiGen training pool in
which Qwen3-8B under a validated terminal-agent scaffold produces enough
mixed-signal tasks to test the fixed primary estimand:

> `Hierarchical − Hindsight` after outcome-aware turn credit has been
> established.

Calibration first separates scaffold capability from task difficulty. It does
not use a calibration result to relabel v2.1 or to select a v2.2 blind set
after seeing confirmatory rewards.

## What v2.1 changed about the plan

The v2.1 ledger contains 1,527 recorded turns. Canonical reparsing gives 319
valid commands, 1 valid done action, and 1,207 parser-invalid outputs. Of the
invalid outputs, 1,206/1,207 reach at least the reconstructed 256-token
per-turn cap; 1,116 are unclosed-think outputs. The stored
`termination_reason=length` field is also a mixed stop/finalization signal,
not a pure episode termination label.

Therefore horizon-only calibration would confound two questions:

1. Can the model produce a parser-valid action before the generation budget
   is exhausted?
2. Once valid actions are available, is the interaction horizon sufficient?

The protocol below answers them in that order.

## Recommended protocol: Stage 0A, then Stage 0B, then one fixed screen

### Stage 0A — DEV generation/action-format calibration

This is a permanently DEV-only engineering panel. No DEV task may later be a
formal training or blind task.

Before the first DEV call, freeze:

- 12 DEV-only tasks, excluding every identity used in v1, Task 13, Task 14,
  Task 15, Task 16, and v2.1;
- horizon fixed at 4;
- Qwen3-8B checkpoint, prompt, parser, observation format, sampling policy,
  rollout seeds, command timeout, verifier isolation, and teardown;
- the following six configuration cells:
  `thinking_mode ∈ {current_thinking, explicit_nonthinking}` crossed with
  `max_generate_length ∈ {256, 512, 1024}`;
- four independent rollouts per task/configuration.

The explicit nonthinking cell is included because the v2.1 raw outputs show
unclosed `<think>` as the dominant observable failure. It is an engineering
comparison, not an algorithm arm, and is chosen only by the predeclared
format gate below—not by task reward.

Stage 0A costs `12 × 6 × 4 = 288` DEV rollouts. For every cell report:

- canonical valid-action fraction, where valid means command or done;
- parser-invalid turn fraction;
- fraction of reconstructed outputs at least 250 and at least 256 tokens;
- unclosed-think and partial-command fractions;
- command-timeout and lifecycle-failure rates;
- explicit episode stop-cause counts from a new structured field, not from
  `termination_reason`.

The cell pass rule is fixed before execution:

- rollout-level valid-action coverage at least 80%;
- parser-invalid turn fraction at most 20%;
- at most 20% of turns at or above the configured generation cap;
- zero unexplained lifecycle/teardown failures;
- command-timeout rate at most 5%.

Select the smallest generation budget among passing cells. If both thinking
modes pass at that budget, select the cell with higher valid-action fraction;
if still tied, prefer `current_thinking`. If no cell passes, stop as
`BLOCKED_ACTION_FORMAT_GATE`. No success-reward metric participates in this
choice.

### Stage 0B — DEV horizon calibration

Only after Stage 0A selects one generation/action-format cell, hold that cell
and every other scaffold setting fixed. On the same permanently DEV-only
panel, compare horizons `[4, 6, 8]` with four independent rollouts per
task/horizon, for `12 × 3 × 4 = 144` additional DEV rollouts.

Use these predeclared engineering endpoints:

- rollout-level valid-action coverage at least 80%;
- parser-invalid turn fraction at most 20%;
- command-timeout rate at most 5%;
- zero unexplained lifecycle/teardown failures;
- no more than 20% of rollouts reaching the explicit max-turn boundary
  without a valid done action, measured by a dedicated structured stop-cause
  field.

Choose the smallest horizon that passes all criteria. If none passes, stop as
`BLOCKED_HORIZON_GATE`. Do not choose a horizon by success reward or by
looking for a favorable task subset.

### DEV-B — independent capability-validation panel

After Stage 0A/0B freeze the scaffold, materialize a separate fixed panel of
48 structurally qualified DEV-B tasks, excluding all prior task identities
and excluding the Stage-0 panel forever. Freeze their order and manifests
before their target-model calls. Run exactly 8 Qwen3-8B screening rollouts per
DEV-B task under the selected scaffold. DEV-B is not a formal train set or
blind set.

Let `K_B` be the number of DEV-B tasks with 2–6 successes out of 8. Compute a
one-sided 95% Wilson lower bound `q_lower` for the task-level qualifier
probability from `K_B / 48`. This estimate is used only by the formula below;
it does not select individual future task identities.

Define:

```text
n_star = the smallest integer n >= 1 such that
         P[Binomial(n, q_lower) >= 6] >= 0.80
```

If `q_lower == 0`, or if no `n_star <= 288` exists, stop as
`BLOCKED_TRAIN_POOL_CAP`. Otherwise set the fixed Stage-1 window size to:

```text
N = max(48, n_star)
```

The value 288 is therefore a preregistered cost cap, not a hard-coded final
window size. The minimum of 48 preserves a meaningful fixed screen even when
the DEV-B estimate is optimistic. The probability calculation is a planning
rule, not a claim about future realized success.

## Stage 1 — fresh confirmatory identities and training-screen window

1. From the untouched TermiGen universe, first freeze 12 blind primary and 2
   blind alternate identities by deterministic structural ordering. No target
   Qwen reward may be generated for those identities before this commit.
2. After the blind freeze, freeze exactly `N` structurally qualified,
   non-blind candidates in the same deterministic order. Exclude every prior
   project identity and every DEV-A/DEV-B identity.
3. Process all `N` candidates exactly eight times with the Stage-0-selected
   scaffold. Keep the qualifier rule at 2–6/8 and take the first six
   qualifiers by frozen rank.
4. Do not adaptively extend the window, change the threshold, swap tasks, or
   resample a completed trajectory. If fewer than six qualifiers are found,
   close v2.2 as `BLOCKED_TRAIN_POOL` and do not start training.

## Stage 2 — eventual outcome-producing experiment

Only after Stage 1 passes and a separate preflight approval:

- freeze fresh training tasks, blind tasks, seeds, 20-update budget, analyzer,
  teacher guideline source, and checkpoint semantics;
- run only `Hindsight` and `Hindsight + RLSD token refinement`;
- preserve the primary estimand `Hierarchical − Hindsight`;
- evaluate only on the pre-frozen blind set after all training runs complete.

This proposal does not authorize Stage 2.

## Freeze and anti-contamination rules

The following must be committed before any target-model reward in Stage 1:

- source revision, ordered universe, exclusion manifest, and task-tree hashes;
- blind manifest and the formula-resolved Stage-1 window;
- Stage-0-selected thinking mode, generation budget, horizon, and all
  runtime/scaffold parameters;
- rollout seed formula and sampling config;
- qualifier rule, stopping rule, and selection order;
- analysis script and primary endpoint;
- teacher-guideline provenance rules.

The 12+2 blind identities must be frozen before Qwen reward screening. DEV-A
and DEV-B tasks are permanently excluded. Formal v2.1 outcomes may inform
only the diagnosis and the predeclared planning formula; they may not pick
individual v2.2 task identities.

## Cost and risks

Stage 0A costs 288 DEV rollouts and Stage 0B costs 144. DEV-B costs 384
rollouts. Stage 1 costs `8N` screening rollouts, with `48 <= N <= 288`.
The materialization plan must budget for the corresponding immutable
environment evidence before any target-model calls.

The main residual risk is that action validity improves while reward remains
floor-heavy. That outcome would identify task difficulty as the remaining
blocker without conflating it with parser failure. Conversely, if validity
does not improve at any predeclared generation budget, no larger candidate
window should be started.

## Decision requested

Supervisor review is requested for the C-first, generation-first calibration
design only. No model call, task materialization, training, critic, teacher,
guideline generation, or blind evaluation is authorized by this document.
