# Codex Task 13 — Turn-Credit Instrumentation and Estimator Design

## 0. Purpose

Task 11 formally showed no Terminal-RLSD improvement over plain GRPO. Task 12 diagnosed that token-level teacher signal exists but the effective transform is near identity and lacks explicit turn-level credit structure.

This task is **not a new formal efficacy experiment**.

Goal:

1. make multi-turn rollout provenance fully auditable at trajectory / turn / token granularity;
2. identify and prototype the smallest viable turn-level credit estimator;
3. prove the instrumentation and estimator mechanics on bounded non-formal smoke data;
4. prepare, but do not start, a v2 pilot.

Read first:

- `codex/SHARED_LAB_SERVER_SAFETY.md`
- `codex/EXECUTION_ENVIRONMENT_POLICY.md`
- `docs/24_FORMAL_MULTI_SEED_POC_REPORT.md`
- `docs/25_SUPERVISOR_TASK11_RESULT_REVIEW.md`
- `docs/26_TASK12_POSTHOC_NEGATIVE_RESULT_DIAGNOSIS.md`
- `docs/27_SUPERVISOR_TASK12_REVIEW_AND_V2_DIRECTION.md`

## 1. Hard scientific constraints

Do not:

- change or reinterpret formal-v1 results;
- add seeds to v1;
- sweep v1 lambda / clip post hoc;
- use formal-v1 held-out tasks for v2 tuning or model selection;
- start a formal v2 training run;
- claim that hierarchical credit improves success before an outcome-producing experiment.

The old held-out set is now historical diagnostic data only.

## 2. Preserve full rollout provenance

Extend the project-side rollout/evidence path so every training trajectory can be reconstructed into turns.

Required identifiers / fields:

- `task_id`;
- `rollout_id`;
- `group_id` or prompt uid;
- training/eval seed;
- condition/method;
- terminal verifier reward;
- raw group-relative trajectory advantage;
- environment turn index;
- action start/end token offsets in the flattened response;
- observation start/end token offsets;
- command/action text boundary metadata where available;
- `loss_mask` span for the turn;
- response token IDs for the action span;
- per-action token student log-probs;
- per-turn aggregate student log-prob / mean NLL;
- if a teacher is evaluated: aligned teacher log-probs and per-turn teacher-student delta summaries;
- stop/length/incomplete termination reason.

Do not log secrets or unrelated host/system data.

The schema must make the following mapping explicit and mechanically checkable:

`trajectory -> turn -> action token positions`.

## 3. Invariants / tests

Add automated tests proving:

1. every `loss_mask=1` token belongs to exactly one action turn;
2. observation/template tokens belong to no action-credit span;
3. action spans do not overlap and are ordered by turn index;
4. concatenating stored action/observation spans reproduces the flattened multi-turn ordering;
5. terminal reward and raw trajectory advantage are attached to the correct rollout/group;
6. teacher target response IDs remain identical to student sampled response IDs whenever teacher scoring is enabled;
7. provenance survives variable-length action and observation turns;
8. serialization/deserialization preserves all IDs and offsets exactly.

Use synthetic tests first, then one bounded real Endless rollout smoke.

## 4. Candidate turn-credit estimators

Do not immediately implement a large post-hoc-critic training system. First compare the engineering requirements and assumptions of at least these two families.

### Candidate A — hindsight/post-hoc critic turn credit

Conceptual target inspired by current long-horizon Agent RL literature:

- critic receives trajectory context plus final outcome / hindsight information;
- critic produces a score or contribution estimate for each turn;
- turn-level advantage is combined with the episode/group-relative signal;
- critic itself must not accidentally receive future information at student rollout time; post-hoc use is allowed only for training credit.

Document:

- critic input;
- critic output schema;
- whether critic is frozen or trained;
- number of extra forward/generation calls;
- deterministic parsing/validation requirements;
- failure fallback;
- estimated GPU/token cost.

### Candidate B — critic-free turn criticality / uncertainty credit

Prototype a simple critic-free signal from quantities already available during rollout, e.g. per-turn action NLL / uncertainty / group-relative turn statistics.

Important: do **not** claim that NLL equals causal importance. Treat it only as a candidate criticality proxy.

Document:

- exact formula;
- normalization within trajectory/group;
- how episode-level GRPO advantage and turn-level term are mixed;
- boundedness / clipping;
- behavior on one-turn episodes;
- behavior when all group rewards are homogeneous.

## 5. Minimum estimator interface

Create a project-local interface such as:

```python
estimate_turn_credit(batch, provenance, config) -> turn_advantages, diagnostics
```

Requirements:

- input and output shapes documented;
- no observation token gets turn/action credit;
- every turn advantage maps back to token spans without ambiguity;
- feature-flagged and baseline-off by default;
- finite-value checks;
- no hidden fallback to trajectory-wide broadcasting without an explicit diagnostic.

Do not yet integrate this into a long formal trainer run.

## 6. Bounded real smoke

Use only the minimum resources needed.

Allowed:

- one or a few real Endless multi-turn rollouts from non-held-out / newly designated smoke tasks;
- no optimizer update, or at most a purely synthetic gradient unit test if needed;
- one GPU if required for rollout/model scoring.

Not allowed:

- any formal v2 outcome comparison;
- repeated screening/tuning on the future held-out pool;
- using formal-v1 held-out reward as a tuning target.

For each real smoke rollout, produce a human-readable table:

| rollout | terminal reward | turn | action summary | token span | mean NLL | candidate turn credit | optional teacher delta |

The table is for mechanism inspection, not efficacy claims.

## 7. Decision gate for v2 pilot design

At the end, recommend one of:

- `READY_FOR_TURN_CREDIT_PILOT`
- `NEEDS_ESTIMATOR_REDESIGN`
- `INSTRUMENTATION_BLOCKED`

`READY_FOR_TURN_CREDIT_PILOT` requires:

- all provenance invariants pass;
- turn/action spans are correct on real multi-turn rollout;
- at least one candidate turn-credit estimator produces finite, nontrivial, auditable turn variation;
- no held-out leakage;
- a bounded computational-cost estimate exists.

Do **not** require a success improvement in this task.

## 8. v2 task-pool consequence

Create a short plan for a future fresh v2 task pool:

- fresh training candidates;
- fresh held-out tasks never used in formal-v1 diagnosis or tuning;
- mixed-signal screening criteria;
- no overlap with formal-v1 held-out primary evaluation set.

Do not run the full new screening unless needed for the bounded smoke.

## 9. Deliverables

Create:

- `docs/28_TURN_CREDIT_INSTRUMENTATION_AND_ESTIMATOR_REPORT.md`
- a committed provenance schema / example JSON;
- unit tests for span/ID invariants;
- estimator prototype(s) and diagnostics;
- bounded smoke script if needed;
- a concise v2 pilot recommendation.

Do not commit model weights, raw large rollout dumps, SIF images, caches, or credentials.

Suggested commit message:

`feat: add turn-credit provenance and estimator prototype`

## 10. Completion reply

Reply with:

```text
Task 13 turn-credit design complete.

Commit: <sha>
Overall: PASS / BLOCKED
Provenance invariants: PASS / FAIL
Real multi-turn span audit: PASS / FAIL / NOT_RUN
Candidate A hindsight critic design: COMPLETE / BLOCKED
Candidate B critic-free prototype: PASS / FAIL
Nontrivial turn variation: PASS / FAIL
New training performed: NO
Decision: READY_FOR_TURN_CREDIT_PILOT / NEEDS_ESTIMATOR_REDESIGN / INSTRUMENTATION_BLOCKED
Report: docs/28_TURN_CREDIT_INSTRUMENTATION_AND_ESTIMATOR_REPORT.md
```
