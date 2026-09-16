# Task 12 — Post-hoc Negative-Result Mechanism Diagnosis

Date: 2026-09-16
Scope: existing Task 11 artifacts only
Formal v1 result: unchanged

## 1. Executive conclusion

Task 12 did not run training, generate a rollout, or change any formal v1
artifact. The available evidence supports a specific mechanism concern:

> The token-level teacher signal is measurable, but the frozen transform is
> usually close to identity after clipping/interpolation and shows a consistent
> directional asymmetry: sampled positive-advantage tokens are slightly
> downweighted while negative-advantage tokens are slightly upweighted.

This is compatible with a missing turn-level credit variable, but the current
artifacts do not contain task IDs, trajectory IDs, or turn boundaries for the
compact token evidence. Therefore they cannot establish causal action credit or
prove that a hierarchical method will win.

**Decision: `PIVOT_TO_HIERARCHICAL_CREDIT`.** This is a research-design
recommendation, not a new efficacy claim. The next experiment must be a
separate preregistered protocol and must first preserve turn/action provenance.

## 2. Data availability and provenance

All inputs were read from the completed Task 11 server tree:

| artifact | availability |
|---|---|
| final formal aggregate and frozen analysis | available; 10 runs / 640 trajectories |
| baseline metrics | available; 5 seeds × 20 updates |
| RLSD metrics | available; 5 seeds × 20 updates |
| compact RLSD evidence | available; 320 JSON files per seed, 1,600 total |
| RLSD training-input dumps | available; 20 per RLSD seed, but no task/trajectory metadata |
| held-out task-level outcomes | available through the frozen aggregate |
| training-task outcomes by task | unavailable in retained artifacts |
| turn boundaries/action semantic spans | unavailable in compact evidence |

Each compact evidence file contains 64 token slots. Across the five seeds this
is 102,400 sampled action-token slots. Every sampled file has `loss_mask=1`,
row ID 0, and token columns 3–66; this is an action-token diagnostic sample,
not a full trajectory reconstruction. No model was loaded and no GPU was used
for this diagnosis.

The exact input hashes and the evidence-file combined hash are in
`docs/evidence/formal_poc_v1/posthoc/posthoc_diagnosis.json`.

## 3. Mechanism-level RLSD diagnostics

The implemented transform is:

```text
delta = teacher_logp - student_logp
weight = exp(sign(A) * delta)
clipped_weight = clamp(weight, 0.8, 1.2)
effective_reweight = 0.5 + 0.5 * clipped_weight
A_hat = A * effective_reweight
```

Across all 100 RLSD updates, full-batch diagnostics averaged:

| signal | mean |
|---|---:|
| action-token ratio | 68.37% |
| `delta_mean` | −0.0429 |
| `delta_abs_mean` | 0.0814 |
| low-clip ratio | 1.99% |
| high-clip ratio | 2.39% |
| teacher forward time | 2.38 s/update |
| missing-oracle ratio | 0% |

The compact evidence sample gives a more tail-sensitive but less representative
view:

- `delta_mean` averaged −0.113 across seeds and was negative for every seed;
- `delta_abs_mean` averaged 0.149;
- raw `weight` had median 1.0, but rare very large/small values, with per-seed
  maxima reaching as high as approximately `6.8e11`;
- the effective multiplier averaged 1.00017 across seeds;
- `|A_hat-A|` averaged 0.00582;
- 40.6% of nonzero-advantage sampled action tokens changed by more than
  `1e-8`;
- sampled low/high clip ratios were approximately 2.38%/2.82%.

Thus the transform is not inactive, but its typical effective change is small;
it is also not broadly saturated at the clip bounds. The raw-weight tails are
mostly discarded by clipping. Raw `weight_mean` is therefore not a stable
effect-size summary; the bounded effective multiplier and `A_hat-A` are the
more interpretable quantities.

### Advantage-sign asymmetry

The evidence can separate positive- and negative-advantage token groups, but it
cannot attach those tokens to absolute success/failure labels or tasks:

| sampled group | `delta_mean` | effective multiplier | low clip | high clip | `|A_hat-A|` |
|---|---:|---:|---:|---:|---:|
| positive `A` | −0.120 | 0.9970 | 5.76% | 2.62% | 0.0102 |
| negative `A` | −0.104 | 1.0029 | 2.10% | 5.87% | 0.0083 |

Because `delta` is mostly negative, the current sign-dependent formula tends to
downweight positive-advantage tokens and upweight negative-advantage tokens.
This is a concrete directional diagnostic, not a causal proof that a particular
command was harmful.

## 4. Does teacher/student delta discriminate useful behavior?

The existing compact evidence does not contain a trajectory ID, task ID,
verifier outcome, or turn index. Therefore a successful-versus-failed
trajectory comparison, a task-conditioned AUC, and a causal action-credit test
are **not available**.

The positive/negative advantage split is only a weaker within-group proxy. It
shows a consistent sign asymmetry in the teacher signal, but it cannot tell
whether the teacher preferred a causally useful action, a later correction, or
merely a different command wording. No success-alignment claim is made.

## 5. Where reweighting is applied

The compact evidence proves that the transform is applied on action-token
positions only. It does not preserve observation spans, turn boundaries,
command boundaries, or semantic action labels. The retained training-input
dumps also omit task/trajectory metadata.

Consequently, early/middle/late-turn aggregation, final-action versus earlier
action comparison, command-length analysis, and boilerplate-versus-decisive
command analysis are **UNTESTABLE WITH CURRENT ARTIFACTS**. This is the main
observability gap motivating a turn-aware follow-up protocol.

## 6. Seed-level relation to outcomes

The table below joins the frozen held-out result with post-hoc RLSD metrics. It
is descriptive only (`n=5`):

| seed | held-out Δ pp | training AUC Δ | final-5 reward Δ | homogeneous | nonzero-grad | mean `|delta|` | low/high clip | teacher time |
|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| 11 | +6.25 | +0.594 | +0.063 | 0.400 | 1.00 | 0.136 | 1.96% / 2.31% | 58.2 s |
| 23 | −12.50 | −1.094 | −0.125 | 0.313 | 1.00 | 0.138 | 2.13% / 2.65% | 56.1 s |
| 37 | +3.125 | +0.813 | +0.075 | 0.263 | 0.95 | 0.162 | 2.28% / 2.73% | 55.5 s |
| 53 | −3.125 | −0.563 | −0.125 | 0.513 | 0.95 | 0.167 | 1.54% / 1.76% | 33.4 s |
| 71 | −15.625 | −0.594 | −0.063 | 0.325 | 1.00 | 0.141 | 2.05% / 2.50% | 34.6 s |

Seeds 23 and 71 are the most negative outcome seeds, but they do not share a
clear unique clipping or delta profile. Seed 53 has the largest mean absolute
delta but only a mildly negative held-out difference; seed 37 has similarly
large delta and a positive difference. The artifacts therefore do not support
a simple “larger teacher signal causes the negative seed” explanation.

The recorded runtime events were the already-documented baseline seed-11
startup/OOM recovery and RLSD seed-53 disk-full restart. They were not modified
or reinterpreted by this diagnosis.

## 7. Task-level structure

The frozen task-level result was reproduced from the existing formal aggregate:

| preregistered stratum | mean RLSD − baseline | interpretation |
|---|---:|---|
| harder, 4 tasks | 0.0 pp | no method separation in this sample |
| boundary, 2 tasks | −10.0 pp | negative separation, dominated by `511e8746` |
| easier, 2 tasks | −7.5 pp | negative separation, dominated by `3bda8695` |

Task-level means were:

- `task_000000_090b53a5`: 0 pp
- `task_000000_0acea65f`: 0 pp
- `task_000000_188c3217`: 0 pp
- `task_000000_285a29d3`: 0 pp
- `task_000000_283f8836`: +2.5 pp
- `task_000000_325e2f23`: −2.5 pp
- `task_000000_3bda8695`: −12.5 pp
- `task_000000_511e8746`: −22.5 pp

This supports the supervisor's observation that the floor-heavy harder tasks
reduce endpoint sensitivity and that the negative point estimate is concentrated
on already-solvable/boundary tasks. It does not show that task composition is
the sole cause: RLSD also failed to improve training reward AUC or final-five
reward on average.

Training-task effects by task cannot be reconstructed because the retained
training dumps have no task IDs. No task-specific training claim is made.

## 8. Gradient and signal quality

Across 100 updates per condition, the existing metrics were:

| metric | baseline | RLSD |
|---|---:|---:|
| raw grad norm mean | 1.042 | 1.118 |
| raw advantage absolute mean | 0.425 | 0.493 |
| policy entropy mean | 0.0736 | 0.0760 |
| homogeneous-group fraction | 0.4425 | 0.3625 |
| nonzero-gradient update fraction | 0.96 | 0.98 |
| PPO clip ratio | 0 | 0 |

RLSD did not simply disappear: it modestly increased raw gradient magnitude,
reduced homogeneous groups, and changed a substantial minority of sampled
advantage tokens. But these changes did not translate into a positive training
reward or held-out endpoint. The evidence is more consistent with rescaling or
reorienting existing gradients than with reliably rescuing otherwise useless
updates.

## 9. Oracle / teacher plausibility audit

All six oracle rows are teacher-only and contain task-level solution guidance.
Examples include:

- replace only database password/API-key values and emit an exact two-line
  audit log;
- repair three named symbolic links, preserve the already-correct link, and
  emit an exact sorted listing;
- enable maintenance in two configuration files and emit an exact three-line
  change log;
- create a virtual environment, install one allow-listed package without
  dependencies, and emit an exact two-row CSV.

These guidelines are useful privileged task knowledge. They specify what the
completed solution should contain, but they do not provide a calibrated
contribution for each observed environment turn or each token in a sampled
command. The artifact therefore supports the distinction between “oracle
knowledge exists” and “oracle knowledge is a valid long-horizon credit
estimator.”

## 10. Hypothesis assessment

| hypothesis | assessment | reason |
|---|---|---|
| H1. Token-level teacher gap is poorly aligned with causal turn/action contribution. | **PARTIALLY SUPPORTED** | The gap is directionally asymmetric against positive advantage in the compact sample, but causal turn/action alignment is not identifiable without trajectory and turn labels. |
| H2. The privileged oracle gives task knowledge but not calibrated temporal credit. | **PARTIALLY SUPPORTED** | The six guidelines are task-level plans with no temporal annotations; the missing outcome/turn linkage prevents a stronger claim. |
| H3. Reweighting is too weak or clip-saturated. | **SUPPORTED BY CURRENT DIAGNOSTICS** | Effective multiplier mean is approximately 1.000, `|A_hat-A|` is small, and only about 4–5% of sampled tokens hit clip bounds; rare raw-weight tails are discarded. The evidence points to weak effective perturbation, not broad saturation. |
| H4. Hierarchical trajectory → turn → token credit is better motivated than direct trajectory-to-token reweighting. | **PARTIALLY SUPPORTED** | The direct transform has no turn variable and the oracle is task-level, so hierarchical credit is better motivated; superiority is not proven. |
| H5. The negative effect is primarily a floor-heavy held-out-set artifact. | **PARTIALLY SUPPORTED** | Harder tasks show 0 pp separation and negatives concentrate on boundary/easier tasks, but training reward summaries also fail to favor RLSD. |

## 11. Decision and minimal next experiment

### Decision: `PIVOT_TO_HIERARCHICAL_CREDIT`

Do not add seeds to formal v1 and do not perform a post-hoc lambda/clip sweep.
The current evidence is sufficient to motivate a different credit granularity,
but not to claim that it will improve efficacy.

Before any v2 training, create an auditable rollout representation containing
`task_id`, `rollout_id`, environment turn index, action span, observation span,
terminal reward, and teacher/student scores. Then preregister the smallest
three-arm comparison:

1. plain GRPO;
2. GRPO with turn-level/hindsight credit;
3. GRPO with the current Terminal-RLSD token refinement.

Keep task membership, model, evaluation isolation, and analysis rules fixed in
that new protocol. Add the combined turn-level-plus-token-refinement arm only
if the first three arms establish that the turn-level signal is meaningful.
No arm, seed, or training step was run in Task 12.

## 12. Environment and safety record

- `YWJ_ROOT`: `/mnt/data/ywj`
- read-only inputs and analysis outputs: `/mnt/data/ywj/formal_poc_v1`
- Python environment inspected/used: `/mnt/data/ywj/rlsd_terminal_runtime08/venv`
- model path referenced but not loaded: `/mnt/data/ywj/seta_reproduction_20260826/models/Qwen3-8B`
- GPUs used: none; diagnosis was CPU-side JSON/metric analysis
- project-created processes: only short-lived analysis commands
- no non-project process was killed, paused, or modified
- no system-wide configuration, shared cache, or other user's file was changed
- no privileged operation was required
