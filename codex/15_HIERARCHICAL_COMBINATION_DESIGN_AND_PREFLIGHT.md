# Codex Task 15 — Hierarchical Combination Design and Preflight

## Status

Design/preflight only. **Do not start outcome-producing training.**

Read first:

1. `codex/SHARED_LAB_SERVER_SAFETY.md`
2. `codex/EXECUTION_ENVIRONMENT_POLICY.md`
3. `docs/24_FORMAL_MULTI_SEED_POC_REPORT.md`
4. `docs/26_TASK12_POSTHOC_NEGATIVE_RESULT_DIAGNOSIS.md`
5. `docs/28_TURN_CREDIT_INSTRUMENTATION_AND_ESTIMATOR_REPORT.md`
6. `docs/31_TURN_CREDIT_GATING_PILOT_REPORT.md`
7. `docs/32_SUPERVISOR_TASK14_REVIEW_AND_TASK15_DESIGN.md`

## Goal

Prepare an auditable hierarchical credit implementation and preregistration skeleton for the next bounded pilot:

```text
GRPO
vs
Hindsight-turn
vs
Hindsight-turn + RLSD-token
```

The task ends before the first optimizer update.

## Scientific semantics

Implement exactly the hierarchy frozen in the supervisor design:

```text
A_episode
  -> hindsight transform
A_turn
  -> RLSD token transform using sign(A_turn)
A_token
```

For the combined arm:

```text
Delta = stop_grad(logP_teacher - logP_student)
raw_weight = exp(sign(A_turn) * Delta)
r_token = 0.5 + 0.5 * clip(raw_weight, 0.8, 1.2)
A_token = A_turn * r_token
```

Do not use `sign(A_episode)` after a turn advantage has been produced.

Do not tune `beta`, turn clip, `lambda`, or token clip in this task.

## Required implementation invariants

- baseline arm leaves original GRPO advantages unchanged;
- hindsight-only arm reproduces Task-14 turn-credit semantics;
- combined arm changes only action-token positions within each turn;
- observation/template spans remain zero-credit;
- teacher target token IDs exactly equal the sampled student action IDs;
- teacher forward is detached and training-only;
- hindsight critic is post-hoc and never exposed to rollout policy;
- if `A_turn == 0`, all tokens in that turn remain zero advantage;
- invalid critic output falls back explicitly according to Task-14 contract;
- invalid/missing teacher score fails closed or uses the already-defined RLSD fallback; never fabricate credit;
- no hidden renormalization after the two frozen bounded transforms.

Add unit tests that numerically verify these semantics on synthetic multi-turn trajectories.

## Provenance additions

Persist enough compact provenance to audit both hierarchy levels:

- task_id, rollout_id, group_id, seed, condition;
- terminal reward;
- `A_episode`;
- per-turn critic score / normalized `z_turn` / `A_turn`;
- per-token teacher/student log-prob delta for sampled action spans;
- raw token weight / clipped token weight / effective multiplier;
- `A_token`;
- action/observation offsets and loss mask;
- critic validity/fallback;
- teacher validity/fallback.

Do not commit raw full conversations.

## Fresh task-pool design

Create a deterministic new Task-15 candidate-pool plan with a new selection salt. Do not yet run outcome-producing model screening unless explicitly needed for a zero-update smoke.

Build an exclusion manifest containing every known task from:

- Formal v1 training;
- Formal v1 held-out;
- Task 13 smoke;
- Task 14 training;
- Task 14 evaluation.

Plan three disjoint subsets:

1. development/screening tasks — may have outcomes observed later;
2. engineering smoke tasks — never eligible for primary evaluation;
3. blind primary evaluation tasks — verifier-valid identity may be checked, but no base-model reward screening outcome may be inspected before final evaluation.

Do not freeze a difficulty-balanced primary evaluation set using observed base-model rewards.

## Initial preregistration structure

Prepare, but do not silently amend later:

`docs/33_TASK15_HIERARCHICAL_COMBINATION_PREREGISTRATION.md`

It must contain placeholders/frozen decisions for:

- exact scientific question;
- three arms;
- estimator formulas and coefficients;
- model/runtime versions;
- fresh data revision and exclusion rules;
- task-pool selection rules;
- training seeds and schedule;
- optimizer and rollout settings;
- evaluation seeds;
- primary endpoint;
- paired comparisons;
- decision labels;
- checkpoint semantics;
- stop conditions.

Once this preregistration is finalized in a later supervisor-approved step, it must be committed before the first optimizer update.

Create a separate amendment directory/template now:

`docs/task15_amendments/README.md`

The original preregistration must never be rewritten to absorb later engineering events.

## Analysis-before-evaluation skeleton

Create a deterministic analyzer now:

`scripts/analyze_task15_hierarchical_pilot.py`

It may initially assert that no evaluation artifacts exist. It must already encode the future fixed analysis shape:

- per-seed task-averaged success;
- `Hindsight - GRPO`;
- `Hierarchical - Hindsight` — this is the key incremental comparison;
- `Hierarchical - GRPO`;
- task-level results;
- training reward AUC/final updates;
- mechanism/fallback/overhead diagnostics.

Do not add result-dependent branches later.

## Canonical final-checkpoint semantics

Implement a helper that exports one semantic final model directory:

`update_<N>_final/`

with a machine-readable metadata JSON containing:

- exact completed optimizer update count;
- source checkpoint/export path;
- policy update count from metrics/log;
- condition and seed;
- initialization identity;
- resolved config hash;
- tokenizer/config hash;
- safetensors index hash;
- per-shard SHA256;
- creation timestamp;
- loadability-smoke status.

The future evaluator must reject a final export whose metadata update count differs from the preregistered `N`.

## Zero-update real mechanism smoke

After unit tests pass, run at most one bounded real multi-turn smoke on a development/engineering task, with **zero optimizer updates**.

The smoke must include a mixed-reward/nonzero-GRPO-advantage group if available under a predeclared bounded retry rule.

For at least one nonzero-advantage trajectory, prove:

1. nontrivial turn variation: some `A_turn != A_episode`;
2. nontrivial token variation inside at least one turn: some `A_token != A_turn`;
3. `sign(A_turn)` is the direction variable used by token RLSD;
4. action-token ownership PASS;
5. teacher/student target-ID equality PASS;
6. finite values throughout;
7. no optimizer update occurred.

Record compact evidence and hashes only.

## No-training hard stop

Task 15 ends after design/preflight. It must report:

- implementation status;
- unit tests;
- provenance status;
- fresh/exclusion manifest status;
- preregistration skeleton status;
- analyzer status;
- canonical final-export helper status;
- zero-update hierarchical smoke status;
- whether nontrivial turn and token variation both occurred;
- `optimizer_updates=0`.

Do not launch any pilot training without a new supervisor decision.

## Suggested completion reply

```text
Task 15 hierarchical design/preflight complete.

Commit: <sha>
Overall: PASS / BLOCKED
Hierarchical formula invariants: PASS / FAIL
Fresh exclusion manifest: PASS / FAIL
Initial preregistration skeleton: COMPLETE
Analysis script precommitted: YES
Canonical update_N_final helper: PASS / FAIL
Zero-update hierarchical smoke: PASS / FAIL
Nontrivial turn variation: YES / NO
Nontrivial token refinement: YES / NO
Optimizer updates: 0
Ready for bounded hierarchical pilot review: YES / NO
Report: <path>
```
