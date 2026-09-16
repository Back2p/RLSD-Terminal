# Codex Task 12 — Post-hoc diagnosis of the formal Terminal-RLSD negative result

## 0. Purpose

Task 11 completed successfully under the frozen `formal-poc-v1` protocol, but the primary held-out result did not support a Terminal-RLSD improvement.

This task is **diagnostic only**.

Do not start new training, add seeds, tune hyperparameters, replace tasks, alter the primary endpoint, or create a new efficacy claim.

Read first:

1. `docs/24_FORMAL_MULTI_SEED_POC_REPORT.md`
2. `docs/25_SUPERVISOR_TASK11_RESULT_REVIEW.md`
3. `docs/20_FORMAL_POC_V1_PREREGISTRATION.md`
4. `docs/22_FORMAL_POC_V1_PREREGISTRATION_AMENDMENT_01.md`
5. `codex/SHARED_LAB_SERVER_SAFETY.md`
6. `codex/EXECUTION_ENVIRONMENT_POLICY.md`

All mutable work remains under `/mnt/data/ywj`.

---

# 1. Hard boundary

Allowed:

- post-hoc analysis of existing Task 11 training logs, metrics, RLSD evidence, saved trajectories and held-out evaluation outputs;
- read-only rescoring / tensor analysis of already generated training trajectories if needed;
- scripts that aggregate or visualize existing data;
- synthetic non-outcome sanity checks.

Not allowed:

- any optimizer update;
- any new formal training trajectory;
- any new held-out evaluation rollout;
- changing lambda, clip, oracle, task membership or seeds and reporting the result as part of v1;
- selecting only favorable seeds/tasks;
- modifying existing formal evidence.

If a required raw artifact no longer exists, report it as unavailable rather than regenerating outcome data.

---

# 2. Questions to answer

## A. Did RLSD produce a meaningful credit signal?

Across all five RLSD seeds and 100 formal updates, aggregate:

- `delta_mean`, `delta_abs_mean`;
- raw `weight_mean` and useful quantiles if recoverable;
- low/high clip ratio;
- effective reweight multiplier distribution;
- `A_hat - A` magnitude;
- fraction of nonzero-advantage action tokens actually changed by RLSD;
- action-token ratio;
- non-finite counts;
- teacher forward time.

Report by:

- seed;
- update;
- task if evidence permits;
- successful vs failed trajectory if evidence permits.

Determine whether the mechanism is mostly:

1. inactive / too weak;
2. strongly saturated by clipping;
3. materially varying but not aligned with success.

Do not infer causality from correlation.

## B. Does teacher/student delta discriminate useful behavior?

Using only already-generated training trajectories / saved evidence:

- compare teacher-student delta statistics for successful vs failed trajectories;
- where possible compare positive-advantage vs negative-advantage groups;
- compute simple descriptive discrimination metrics (e.g. mean gap, rank/AUC-style diagnostic if defensible) without presenting them as a new primary endpoint;
- inspect whether the sign/magnitude of delta is actually different on outcome-relevant examples.

If evidence is only token samples rather than full trajectories, state the limitation explicitly.

## C. Where in the trajectory is reweighting applied?

If action-token evidence allows reconstruction of turn positions:

- aggregate reweighting by turn index;
- early vs middle vs late turns;
- command/action length;
- final action vs earlier actions.

Check whether the current action-token transform spends most of its mass on:

- semantically decisive command content;
- repeated shell syntax / formatting / boilerplate;
- late corrective turns;
- all turns roughly uniformly.

Do not use fragile NLP labeling if source evidence does not support it.

## D. Seed-level relation to outcomes

For seeds 11, 23, 37, 53, 71, create one table with:

- held-out paired delta;
- training reward AUC delta;
- final-five reward delta;
- homogeneous-group fraction;
- nonzero-gradient update fraction;
- mean/median RLSD delta magnitude;
- clip ratios;
- teacher overhead;
- any restart/runtime events.

Question: do the strongly negative seeds 23 and 71 exhibit a distinct RLSD mechanism profile compared with positive seeds 11 and 37?

Keep this descriptive because n=5.

## E. Task-level structure

Reproduce the frozen held-out task-level comparison and group it by the preregistered strata:

- harder;
- boundary;
- easier.

Explicitly show that the four harder tasks produce little/no method separation, and quantify which tasks drive the negative point estimate.

Also inspect training-task reward trajectories by task if available. Determine whether RLSD effect appears task-specific.

## F. Gradient / signal quality

Compare baseline vs RLSD on existing formal updates:

- raw grad norm;
- zero-gradient / nonzero-gradient update fraction;
- homogeneous reward-group fraction;
- raw advantage magnitude;
- policy entropy if available;
- PPO clip ratio if meaningful in the pinned implementation.

For RLSD additionally compare raw `A` vs transformed `A_hat` magnitude.

Question: does RLSD rescue otherwise weak gradients, simply rescale already-useful gradients, or sometimes amplify noisy batches?

## G. Oracle / teacher plausibility audit

Review the six frozen teacher-only oracle guidelines and the saved evidence.

Do not alter them.

Assess whether the current teacher setup primarily provides:

- task-level solution knowledge;
- turn-level state-sensitive guidance;
- token-level stylistic / likelihood preference.

Use concrete examples from existing trajectories if available, with short excerpts only.

The goal is to test the hypothesis that task-level privileged knowledge is not automatically calibrated long-horizon action credit.

---

# 3. Required hypothesis assessment

For each hypothesis below, assign one of:

- SUPPORTED BY CURRENT DIAGNOSTICS
- PARTIALLY SUPPORTED
- NOT SUPPORTED
- UNTESTABLE WITH CURRENT ARTIFACTS

Hypotheses:

H1. Token-level teacher likelihood gap is poorly aligned with causal turn/action contribution.

H2. The privileged oracle supplies useful task knowledge but does not yield calibrated temporal credit.

H3. RLSD reweighting is either too weak or too clip-saturated to preserve informative teacher differences.

H4. A hierarchical `trajectory -> turn -> token` credit design is better motivated than direct trajectory-to-token reweighting.

H5. The apparent negative effect is primarily explained by the small/floor-heavy held-out task set rather than by the training mechanism.

For H4, evidence can only motivate a next experiment; do not claim it is proven superior.

---

# 4. Decision framework for v2

At the end, recommend exactly one of:

### A. STOP_RLSD_TERMINAL_LINE
Use if diagnostics show weak/uninformative teacher credit with no strong reason to expect a principled fix.

### B. RUN_TARGETED_RLSD_V2
Use only if a specific failure mode is identified that can be addressed by one scientifically motivated change, such as a different credit granularity. Do not propose blind lambda/clip sweeps as the main next step.

### C. PIVOT_TO_HIERARCHICAL_CREDIT
Use if evidence suggests token reweighting has signal but lacks temporal/turn structure, motivating a turn-level credit method followed by token-level refinement.

### D. MORE_DIAGNOSIS_REQUIRED
Use if existing artifacts are insufficient to distinguish the hypotheses.

If recommending a new experiment, specify the minimal comparison set, but **do not run it in Task 12**.

Preferred comparison if justified:

- plain GRPO;
- GRPO + turn-level/hindsight credit;
- GRPO + Terminal-RLSD;
- optionally turn-level credit + token-level RLSD only if the first three establish a reason.

---

# 5. Deliverables

Create:

`docs/26_TASK12_POSTHOC_NEGATIVE_RESULT_DIAGNOSIS.md`

Also commit small analysis artifacts/scripts, for example:

- `scripts/diagnose_formal_poc_v1.py`
- compact CSV/JSON summaries under `docs/evidence/formal_poc_v1/posthoc/`

Do not commit raw large conversations, checkpoints, model weights or caches.

The report must contain:

1. data availability / provenance;
2. mechanism-level RLSD diagnostics;
3. seed-level table;
4. task/stratum analysis;
5. gradient/signal analysis;
6. teacher/oracle audit;
7. H1--H5 assessment;
8. one final decision A/B/C/D;
9. minimal proposed next experiment, if any;
10. clear separation between formal preregistered results and post-hoc diagnostics.

Suggested commit message:

`analysis: diagnose formal Terminal-RLSD negative result`

---

# 6. Completion reply

Reply with:

```text
Task 12 post-hoc diagnosis complete.

Commit: <sha>
Overall: PASS / PARTIAL / BLOCKED
Formal v1 result changed: NO
Primary diagnosis: <one sentence>
H1: <status>
H2: <status>
H3: <status>
H4: <status>
H5: <status>
Decision: STOP_RLSD_TERMINAL_LINE / RUN_TARGETED_RLSD_V2 / PIVOT_TO_HIERARCHICAL_CREDIT / MORE_DIAGNOSIS_REQUIRED
New training performed: NO
Report: docs/26_TASK12_POSTHOC_NEGATIVE_RESULT_DIAGNOSIS.md
```
