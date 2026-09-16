# Supervisor Review — Task 12 and v2 Research Direction

Date: 2026-09-16

## Verdict

Task 12 is accepted. The formal v1 result remains unchanged: Terminal-RLSD did not improve the preregistered held-out endpoint over plain GRPO under the frozen Qwen3-8B / Endless / 20-update protocol.

The post-hoc evidence supports a research pivot, not an efficacy claim:

> the privileged-teacher token signal exists, but the implemented trajectory-to-token transform is typically near identity and does not represent turn-level causal contribution.

The next phase should therefore move from direct trajectory-to-token reweighting toward explicit hierarchical credit:

`trajectory outcome -> turn/action credit -> optional token refinement`.

## What the evidence does and does not establish

Accepted observations from Task 12:

- teacher/student token delta is measurable and finite;
- effective RLSD multiplier is close to 1 on average;
- clipping is not broadly saturated, so the main issue is not simply excessive clipping;
- positive-advantage sampled tokens are slightly downweighted on average while negative-advantage tokens are slightly upweighted;
- current compact evidence cannot map token deltas to task IDs, rollout IDs, terminal outcomes, or turn boundaries;
- oracle guidelines encode task-level privileged knowledge, not calibrated temporal contribution;
- negative v1 separation is concentrated on boundary/easier held-out tasks, while harder tasks are largely at the floor.

These observations motivate turn-aware credit but do not prove that a hierarchical method will improve task success.

## Literature cross-check

The pivot is aligned with current long-horizon Agent RL research rather than being invented post hoc to rescue v1.

- HCAPO (2026) explicitly targets sparse-reward long-horizon Agent RL by using an LLM post-hoc critic to refine step-level Q estimates and multi-scale advantages.
- GACA (2026-09) argues that the appropriate credit granularity is state-dependent and adaptively blends episode- and step-level signals using an uncertainty/criticality proxy.
- RAGEN (2025) shows that multi-turn Agent RL can suffer reward-variance cliffs and that coarse outcome-only reward is insufficient for robust reasoning behavior.

These works support testing turn-aware credit as a first-class mechanism before layering token-level refinement.

## Critical protocol consequence for v2

The formal-v1 held-out tasks are no longer clean held-out data for a new research cycle because their outcomes have now been inspected and used for diagnosis. They may be reported as historical diagnostics, but they must not be used for v2 model selection, hyperparameter tuning, or the new primary endpoint.

Any outcome-producing v2 protocol must therefore define a fresh task pool and a fresh held-out set before training outcomes are observed.

## Recommended phased v2 plan

### Phase A — observability and estimator design

Before any new optimizer update, preserve full turn provenance:

- task_id;
- rollout_id;
- group_id / prompt_uid;
- environment turn index;
- action token span;
- observation token span;
- command/action text boundaries;
- terminal reward;
- group-relative trajectory advantage;
- per-turn policy log-prob summaries;
- teacher/student token delta summaries when RLSD is enabled.

The instrumentation must make it possible to reconstruct exactly which action tokens belong to which environment turn and outcome.

### Phase B — turn-credit pilot

Do not jump directly to a new five-seed formal study. First run a bounded pilot on a newly screened mixed-signal task set.

Minimum conceptual arms:

1. plain GRPO;
2. GRPO + turn-level credit;
3. GRPO + current token-level Terminal-RLSD.

The purpose is to establish whether the turn-level signal itself is meaningful. A hierarchical `turn credit + token refinement` arm should only be added after the turn-credit implementation passes mechanism gates and shows nontrivial signal in the pilot.

### Phase C — hierarchical v2

If turn-level credit is validated, define:

`A_turn = turn-aware credit estimator`

then apply token refinement only within the action tokens of that turn:

`A_hat_(turn,token) = A_turn * token_refinement_(turn,token)`.

Do not simply multiply the old trajectory-level GRPO advantage by a stronger RLSD weight.

## Design principle

The next method must be auditable at three levels:

1. trajectory: did the episode succeed?
2. turn/action: which interaction step is assigned positive/negative credit and why?
3. token: within that action, what additional refinement is applied?

If any level cannot be traced back to a concrete rollout, the method is not ready for a formal efficacy experiment.

## Decision

**APPROVE `PIVOT_TO_HIERARCHICAL_CREDIT`.**

Next task: implement provenance-complete turn instrumentation and compare candidate turn-credit estimators without starting formal v2 training.
