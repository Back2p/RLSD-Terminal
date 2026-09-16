# Supervisor Review — Task 13 and Turn-Credit Pilot Decision

Date: 2026-09-16

## Verdict

Task 13 is accepted. The provenance contract, span ownership invariants, and critic-free estimator mechanics are sufficiently auditable to proceed to a bounded turn-credit pilot.

This approval does **not** claim that turn-level credit improves Agent RL. It authorizes a small outcome-producing experiment whose sole purpose is to answer whether explicit per-turn structure is worth taking into a formal v2.

## Key interpretation

Formal v1 showed that direct trajectory-to-token Terminal-RLSD did not improve held-out success. Task 12 found that its effective perturbation was usually near identity and that the privileged teacher supplied task knowledge without an explicit temporal credit variable.

Task 13 fixed the observability gap: each rollout can now preserve task ID, rollout/group ID, terminal reward, raw episode advantage, ordered turn indices, action/observation spans, action token IDs, student/teacher scores, and reconstruction invariants.

The implemented critic-free estimator is useful as a low-cost criticality proxy, but it should not be described as causal credit. It scales episode advantage using per-turn student NLL/uncertainty. Recent GACA work similarly uses uncertainty/NLL as a state-dependent granularity signal, but combines episode- and step-level advantages rather than treating NLL itself as causal contribution. The project should preserve this distinction.

## Pilot research question

The next experiment asks only:

> Does adding explicit turn-level structure to a sparse-reward Terminal Agent produce a more useful learning signal than broadcasting one GRPO trajectory advantage to every action turn?

Do **not** test a turn+token combined method yet. A combined arm is justified only if a turn-level method first shows a meaningful signal over plain GRPO.

## Three-arm pilot

Use three conditions on the same fresh task set, seeds, schedules, model, rollout budget, and optimizer settings:

1. **GRPO baseline** — original episode advantage broadcast to all action tokens.
2. **NLL-turn proxy** — Task 13 critic-free estimator; per-turn NLL criticality rescales episode advantage.
3. **Hindsight-turn critic** — a frozen post-hoc critic reads the completed trajectory and verifier outcome, emits one bounded score per turn, and the scores rescale the same episode advantage.

The current Terminal-RLSD token-only method is **not rerun in this gating pilot**. Its failure mode is already established by formal v1. It remains the planned within-turn refinement if a turn-level signal is later validated.

## Hindsight critic design constraints

The first pilot implementation should use the existing Qwen3-8B checkpoint as a frozen post-hoc critic, unless an already-local smaller compatible checkpoint is available and passes a predeclared equivalence/quality smoke. Do not train the critic in this task.

The critic must receive only post-hoc information from the completed rollout: task prompt, ordered observations/actions, and final verifier outcome. This information is never exposed to the student during rollout.

The critic output must be strict JSON with exactly one record per turn and a bounded scalar `credit_score` plus optional uncertainty. Reject missing/duplicate/non-finite/out-of-range turn records. Invalid critic output falls back to baseline episode advantage with an explicit diagnostic.

For this pilot, use the same conservative outcome-preserving form for both turn estimators:

```text
z_t = bounded, centered, normalized turn score
A_turn_t = A_episode * (1 + beta * z_t)
```

with the same frozen `beta` and clip bound for NLL-turn and hindsight-turn conditions. This isolates **where the turn score comes from** rather than changing the update magnitude separately.

Because the transform multiplies `A_episode`, homogeneous GRPO groups with zero advantage remain zero-signal. The pilot does not claim to solve all-zero/all-one group learning.

## Fresh-task requirement

Formal-v1 training tasks and all inspected formal-v1 held-out tasks are excluded from selection and primary pilot evaluation.

Use a new deterministic Endless candidate pool with recorded dataset revision and selection salt. Before outcome-producing training:

- screen a bounded fresh training-candidate subset using the frozen Qwen3-8B base model only;
- freeze four mixed-signal training tasks in a predeclared band, preferably 2/8--6/8 successes after confirmation;
- freeze four disjoint fresh evaluation tasks that are not used to choose method hyperparameters;
- commit task IDs, provenance, schedule, seeds, estimator parameters, endpoint, and analysis before pilot training.

## Bounded budget

This is a gating pilot, not formal v2.

Recommended budget:

- model: Qwen3-8B;
- seeds: exactly `[13, 29]`;
- conditions: 3;
- updates per condition/seed: 5;
- four distinct training tasks per update;
- four rollouts per task = 16 trajectories/update;
- total training trajectories: `3 × 2 × 5 × 16 = 480`;
- fresh evaluation: 4 tasks × 4 fixed eval seeds × 6 final checkpoints = 96 trajectories.

Keep the validated runtime limits and optimizer settings from formal v1 unless a pre-training engineering check proves they cannot run. Any scientific setting change must be documented before the first pilot outcome.

## Pilot endpoint and gates

Primary gating endpoint: final-checkpoint fresh-eval task-averaged success rate, reported separately for all six runs and paired by seed.

Secondary mechanism gates:

- nontrivial within-trajectory turn-score variation;
- action-only credit ownership;
- valid provenance reconstruction;
- fraction of turns whose `A_turn != A_episode` when `A_episode != 0`;
- magnitude distribution of turn rescaling;
- invalid/fallback critic ratio;
- homogeneous-group fraction and nonzero-gradient update fraction;
- training reward AUC and final-two-update mean reward;
- wall-clock overhead.

Do not use this two-seed pilot to claim statistical superiority. The decision is directional/mechanistic.

## Decision rule after pilot

- `PROMOTE_HINDSIGHT_TURN`: hindsight-turn shows consistent mechanism validity and positive directional performance vs baseline across the two seeds without pathological overhead/fallback.
- `PROMOTE_NLL_TURN`: NLL-turn shows the clearer/stabler signal and hindsight critic does not justify its cost.
- `NEED_MORE_DIAGNOSIS`: neither turn method separates from baseline or signals are unstable.
- `STOP_HIERARCHICAL_PIVOT`: both turn methods are consistently harmful or invalid under the bounded setting.

Only after a turn method is promoted should the project test a fourth arm that applies Terminal-RLSD token refinement *within* turn-level advantages.
