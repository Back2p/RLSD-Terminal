# Codex Task 14 — Fresh-Task Turn-Credit Gating Pilot

## 0. Status

Read first:

1. `codex/SHARED_LAB_SERVER_SAFETY.md`
2. `codex/EXECUTION_ENVIRONMENT_POLICY.md`
3. `docs/24_FORMAL_MULTI_SEED_POC_REPORT.md`
4. `docs/26_TASK12_POSTHOC_NEGATIVE_RESULT_DIAGNOSIS.md`
5. `docs/28_TURN_CREDIT_INSTRUMENTATION_AND_ESTIMATOR_REPORT.md`
6. `docs/29_SUPERVISOR_TASK13_REVIEW_AND_TURN_CREDIT_PILOT_DECISIONS.md`

This is a **bounded outcome-producing gating pilot**, not formal v2. The goal is to determine whether explicit turn-level credit is worth promoting to a later preregistered formal experiment.

Do not reuse formal-v1 held-out tasks for selection or primary pilot evaluation.

---

## 1. Safety boundary

All mutable work must remain under `/mnt/data/ywj`.

No sudo, system/global package changes, global cleanup, other-user process mutation, privileged Docker, or writes outside YWJ.

Inspect GPU/process state read-only before major runs. Use the minimum resources needed for screening and correctness; the bounded pilot may use the validated 8-GPU topology only after all preflight gates pass.

---

## 2. Fixed scientific question

Answer only:

> Does explicit turn-level structure provide a more useful learning signal than broadcasting one trajectory-level GRPO advantage to every action turn in the current Terminal Agent setting?

Do **not** test combined turn+token RLSD in this task.

---

## 3. Three conditions

### Arm A — plain GRPO

Use the original episode/group-relative advantage unchanged on every action-token position.

### Arm B — critic-free NLL-turn proxy

Use `src/terminal_rlsd/turn_credit.py` from Task 13.

Per turn:

```text
u_t = mean negative student log-probability over action tokens
z_t = bounded centered normalized score
A_turn_t = A_episode * (1 + beta * z_t)
```

### Arm C — hindsight-turn critic

Implement the Task 13 Candidate A interface with a frozen post-hoc critic.

Preferred first choice: existing read-only Qwen3-8B checkpoint as critic, using a separate inference pass after each completed rollout. If an already-local smaller compatible model is proposed instead, record it before pilot outcomes and validate deterministic structured output on a bounded smoke; do not download/tune a model after seeing outcome differences.

Critic input:

- task prompt;
- ordered turn actions;
- ordered environment observations;
- terminal verifier outcome.

Student rollout never sees critic output or future observations.

Critic output must be strict JSON with exactly one item per turn:

```json
{"turn_index": 0, "credit_score": 0.0, "uncertainty": 0.0}
```

Use a documented bounded range for `credit_score` and validate all records. Reject missing, duplicate, non-finite, out-of-range, or wrong-turn outputs. Invalid trajectories fall back to original episode advantage and increment a visible fallback metric.

Convert critic scores with the same outcome-preserving transform shape as Arm B:

```text
z_t = bounded centered normalized critic score
A_turn_t = A_episode * (1 + beta * z_t)
```

### Shared estimator parameters

Before any pilot training, freeze and record one common:

- `beta` / mixing strength;
- score clip bound;
- normalization epsilon.

Unless an implementation invariant requires otherwise, use the Task 13 bounded prototype defaults:

```text
beta = 0.5
criticality_clip = 1.0
```

Arm B and C must use the same transform magnitude settings. Only the source of `z_t` differs.

Homogeneous GRPO groups with `A_episode=0` must remain zero-signal in all three arms.

---

## 4. Provenance hard gate

Use the Task 13 provenance schema for every pilot rollout.

Every trajectory must retain:

- task_id;
- rollout_id;
- group_id;
- seed;
- condition;
- terminal reward;
- raw episode advantage;
- termination reason;
- ordered turn indices;
- action spans/token IDs;
- observation/template spans/token IDs;
- student action NLL/log-probs;
- turn estimator score;
- resulting turn advantage;
- optional critic raw output/validity/fallback reason.

Hard invariants:

- action spans correspond exactly to `loss_mask=1`;
- observation/template spans have `loss_mask=0`;
- ordered non-overlap and response round-trip pass;
- no observation token receives actor credit;
- baseline arm numerically matches original advantage broadcast;
- Arm B/C revert explicitly, never silently, on invalid inputs.

Run unit tests plus one real mixed-reward pretraining smoke before optimizer updates.

The smoke must contain at least one nonzero raw GRPO advantage so that nonzero turn advantages are actually observed. If the first bounded task/group is homogeneous, try another predeclared screening candidate; do not tune estimator parameters from the result.

---

## 5. Fresh task pool

Use an official Endless dataset revision available locally or obtainable through the existing approved user-space workflow.

Create a deterministic candidate pool using a new recorded salt, e.g.:

`turn-credit-pilot-v1`

Exclude exact task IDs from:

- formal-v1 six training tasks;
- formal-v1 eight held-out tasks;
- Task 13 smoke task if practical for clean pilot separation.

### Screening

Screen at least 16 fresh verifier-valid candidate tasks with base Qwen3-8B, 4 rollouts/task.

Confirm mixed candidates with 4 additional rollouts.

Freeze four training tasks preferably in confirmed 2/8--6/8 range.

Freeze four disjoint fresh evaluation tasks **before pilot training**. Do not use those evaluation results to tune estimator parameters. Prefer a mix that avoids all-floor primary evaluation; record selection logic before outcomes.

Commit small manifests/provenance, not raw conversations or SIFs.

---

## 6. Freeze pilot protocol before training

Before the first optimizer update, create:

`docs/30_TURN_CREDIT_PILOT_PROTOCOL.md`

It must freeze:

- exact 4 training task IDs;
- exact 4 evaluation task IDs;
- model and runtime versions;
- conditions A/B/C;
- seeds `[13, 29]`;
- task schedule;
- 5 updates/run;
- 4 distinct tasks/update;
- 4 rollouts/task;
- optimizer and rollout settings;
- turn-estimator parameters;
- evaluation seeds (exactly four fixed seeds, chosen and committed before training);
- primary gating endpoint;
- analysis/decision rule.

Run config-equivalence checks so A/B/C differ scientifically only in credit estimator configuration and required critic inference path.

---

## 7. Training budget

Six total runs:

```text
3 conditions × 2 seeds
```

Per run:

```text
5 updates × 16 trajectories = 80 trajectories
```

Total:

```text
480 training trajectories
```

Start all six from the same original Qwen3-8B checkpoint.

Use the validated formal-v1 runtime/optimizer/rollout settings unless the frozen pilot protocol explicitly records an engineering-only change before any outcome. Do not tune after observing pilot results.

Use a deterministic paired execution order that alternates condition order across seeds where possible, and record it before training.

---

## 8. Pilot evaluation

After all six runs complete, evaluate each final checkpoint on the four frozen fresh evaluation tasks with four fixed evaluation seeds.

Total:

```text
4 tasks × 4 rollouts × 6 checkpoints = 96 trajectories
```

Evaluation is student-only:

- no hindsight critic;
- no teacher/oracle;
- no optimizer update;
- frozen student sampling settings;
- unchanged binary Endless verifier reward.

Primary gating endpoint: final-checkpoint task-averaged success rate.

Do not claim significance from two seeds.

---

## 9. Required diagnostics

For every run record:

- training reward by update;
- reward AUC;
- final-two-update mean reward;
- pass@4;
- homogeneous group fraction;
- raw episode advantage stats;
- nonzero-gradient update fraction;
- grad norm;
- wall clock;
- GPU peak memory.

For Arm B/C additionally:

- turn count distribution;
- turn-score mean/std/range;
- within-trajectory nontrivial variation rate;
- fraction of nonzero-advantage turns with `A_turn != A_episode`;
- effective multiplier distribution;
- action-only ownership invariant;
- invalid/fallback ratio.

For hindsight Arm C additionally:

- critic inference time;
- structured-output parse failure rate;
- uncertainty distribution if emitted;
- examples of compact, non-sensitive turn score summaries for audit.

Do not use free-form critic explanations as training signals.

---

## 10. Analysis and decision

Create a deterministic analysis script before inspecting final evaluation aggregates.

Report per-seed final scores:

| seed | GRPO | NLL-turn | Hindsight-turn |
|---:|---:|---:|---:|
| 13 | | | |
| 29 | | | |

Also report paired directional deltas vs GRPO, training AUC, mechanism validity, fallback/overhead, and task-level results.

Decision must use exactly one label:

- `PROMOTE_HINDSIGHT_TURN`
- `PROMOTE_NLL_TURN`
- `NEED_MORE_DIAGNOSIS`
- `STOP_HIERARCHICAL_PIVOT`

A promotion requires more than one lucky aggregate number: both seeds should show compatible directional evidence or one seed should be near-neutral while the other improves, and the mechanism must have nontrivial valid turn variation without pathological fallback/overhead. If results conflict strongly by seed or task, choose `NEED_MORE_DIAGNOSIS`.

No formal-v2 claim is allowed from this pilot.

---

## 11. Stop conditions

Stop rather than patch-and-continue if:

- provenance/action-mask invariants fail;
- baseline no longer matches original GRPO advantage semantics;
- evaluator/critic information leaks into student rollout;
- a fresh eval task is used for tuning;
- reward definition differs across arms;
- Arm C parser/fallback is persistently unreliable;
- NaN/Inf reaches effective actor loss/advantage;
- a scientific setting must change after pilot outcomes are observed;
- shared-server safety would be violated.

---

## 12. Deliverables

Create:

`docs/31_TURN_CREDIT_GATING_PILOT_REPORT.md`

Include:

1. fresh task screening and frozen manifests;
2. exact protocol freeze commit/hash;
3. provenance/mixed-signal smoke evidence;
4. Candidate A implementation details;
5. all six run statuses;
6. 96/96 evaluation status;
7. two-seed three-arm result table;
8. training and mechanism diagnostics;
9. overhead/resource profile;
10. limitations;
11. one of the four frozen decision labels.

Commit small reproducibility artifacts/scripts only; no weights, SIFs, raw full conversations, or caches.

Suggested completion reply:

```text
Turn-credit gating pilot complete.

Commit: <sha>
Overall: PASS / BLOCKED
Fresh training tasks: 4
Fresh evaluation tasks: 4
Runs completed: <n>/6
Evaluation: <n>/96
GRPO mean: ...
NLL-turn mean: ...
Hindsight-turn mean: ...
Decision: PROMOTE_HINDSIGHT_TURN / PROMOTE_NLL_TURN / NEED_MORE_DIAGNOSIS / STOP_HIERARCHICAL_PIVOT
New formal-v2 claim made: NO
Report: docs/31_TURN_CREDIT_GATING_PILOT_REPORT.md
```
