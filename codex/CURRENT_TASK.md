# CURRENT TASK — Close Formal v2.1 as BLOCKED_TRAIN_POOL and Diagnose Train-Pool Difficulty

> Formal v2.1 Qwen screening has completed according to the Supervisor/user completion receipt:
> - 384 / 384 valid screening trajectories;
> - 48 / 48 frozen candidates processed;
> - reward totals: 379 × 0, 5 × 1;
> - exactly 1 qualifier under the preregistered [2,6]/8 rule;
> - unique qualifier:
>   - screen rank 46
>   - ordered index 59
>   - task `distributed_lock_redlock_medium`
>   - 3 / 8 successes;
> - reported final rollout ledger SHA256:
>   `234d77b90af395b107f8c7feca061b25f88774df3be5708e8883c8af1c2ac4fb`;
> - training / critic / teacher / privileged guideline / blind evaluation all remain 0.

This means Formal v2.1 MUST close as:

`BLOCKED_TRAIN_POOL`

Do NOT enter formal training.

This task is now a scientific closeout + post-hoc diagnosis + NEXT-PROTOCOL design task.
It is NOT permission to modify the completed v2.1 screening or adaptively extend its candidate window.

---

## 1. Final audit and freeze of Formal v2.1 screening

Before any further model call, verify the final server artifacts under:

`/mnt/data/ywj/formal_v21_qwen_screening_v21`

Required checks:

1. rollout ledger:
   - exactly 384 rows;
   - unique Cartesian key = ranks 1..48 × slots 1..8;
   - no duplicates / gaps;
   - all effective seeds match the frozen formula;
   - rewards all binary;
   - SHA256 exactly:
     `234d77b90af395b107f8c7feca061b25f88774df3be5708e8883c8af1c2ac4fb`.

2. summary:
   - exactly 48 candidates;
   - all have 8 valid outcomes;
   - qualifier iff successes in [2,6];
   - exactly one qualifier;
   - rank46 / ordered59 / `distributed_lock_redlock_medium` = 3/8.

3. timeout recovery:
   - rank30/slot1 is the single approved same-slot/same-seed infra replay;
   - no extra/ninth rollout exists;
   - no other reward-conditioned resampling occurred.

4. scientific counters:
   - optimizer updates = 0;
   - critic calls = 0;
   - teacher calls = 0;
   - privileged guidelines generated/used = 0;
   - blind primary/alternate rollout/evaluation = 0.

5. resources:
   - formal screening process stopped;
   - owned Ray/vLLM/Apptainer resources released;
   - record final server free space.

If any final claim differs from the completion receipt, STOP and report the discrepancy.

---

## 2. Seal BLOCKED_TRAIN_POOL closeout

Create:

`docs/70_FORMAL_V21_QWEN_TRAINING_SCREEN.md`

Update/create final evidence:

- `docs/evidence/formal_v21/formal_v21_qwen_screening_rollouts.jsonl`
- `docs/evidence/formal_v21/formal_v21_qwen_screening_summary.json`
- `docs/evidence/formal_v21/formal_v21_train_pool_gate.json`

The gate JSON must include:

- status = `BLOCKED_TRAIN_POOL`;
- 48 candidates;
- 384 valid trajectories;
- success total = 5;
- failure total = 379;
- qualifier rule = 2..6 / 8;
- qualifier count = 1;
- required qualifier count = 6;
- unique qualifier identity/result;
- no selected formal six-task training set;
- explicit assertion:
  `formal_v21_training_must_not_start=true`.

Do NOT create a six-task selected-training manifest.

Commit/push the full closeout before any diagnostic work that could involve new model calls.

---

## 3. Post-hoc difficulty diagnosis — completed Formal v2.1 data only

This is diagnostic only. Do not use it to reinterpret the v2.1 primary protocol.

Create:

`docs/72_FORMAL_V21_TRAIN_POOL_DIAGNOSIS.md`

and:

`docs/evidence/formal_v21/formal_v21_train_pool_diagnosis.json`

Analyze the 48 completed tasks from the frozen outcome ledger.

### Required descriptive distribution

Report exactly:

- count of tasks with 0/8 success;
- 1/8;
- 2/8;
- 3/8;
- ... through 8/8;
- overall success rate;
- qualifier rate;
- task IDs for all tasks with >=1 success.

Given the completion receipt, expected distribution should be consistent with:
- one 3/8 task;
- the remaining two successes cannot form another qualifier, so likely two separate 1/8 tasks;
but derive the actual distribution from the ledger, not from inference.

### Required trajectory-level failure taxonomy

Use only already-recorded trajectories/observations/actions.

For each candidate, summarize counts of:

- invalid parser/action;
- explicit command timeout;
- max-turn termination;
- max-input-length/finalize termination;
- agent emitted done;
- verifier reward 0 after apparently normal completion;
- infrastructure/recovery annotations;
- other observable terminal reasons.

Do NOT inspect hidden verifier/test content for the purpose of helping the model.
Do NOT make semantic “how to solve the task” labels from verifier internals.

### Required capability diagnostics

Quantify, where supported by existing logs:

- turns used per rollout;
- command count;
- timeout frequency;
- fraction ending because max_turns was exhausted;
- fraction ending by explicit done;
- fraction ending by input-length cap;
- command return-code patterns;
- task families / runtime categories if those labels are present in frozen public task metadata.

Goal:
distinguish among:
1. task set intrinsically too hard for Qwen3-8B;
2. 4-turn horizon too restrictive;
3. parser/scaffold mismatch;
4. environment command latency/timeout issue;
5. verifier harshness with near-miss behavior.

Do not change the completed outcomes.

---

## 4. Decision rule: Formal v2.1 is scientifically CLOSED

Regardless of diagnostic findings:

- do NOT lower the 2/8 threshold;
- do NOT take rank46 plus five 1/8 or 0/8 tasks;
- do NOT extend the same 48-window;
- do NOT search farther in the same frozen order and call it Formal v2.1;
- do NOT increase max_turns within Formal v2.1;
- do NOT switch model within Formal v2.1;
- do NOT generate guidelines;
- do NOT start either training arm.

Formal v2.1 is a valid negative feasibility/data-gate result:

> The preregistered fixed 48-task TermiGen screening window did not yield the required six medium-difficulty training tasks for read-only Qwen3-8B under the frozen 4-turn Agent scaffold.

That statement is allowed.
Do not claim the hierarchical RL algorithm failed; it was never trained/tested in this confirmatory phase.

---

## 5. Design a NEW protocol: Formal v2.2 train-pool capability calibration

After the v2.1 closeout commit is pushed, draft — but do NOT execute — a new preregistration proposal:

`docs/73_FORMAL_V22_TRAIN_POOL_CALIBRATION_PROPOSAL.md`

This is a NEW protocol, not an amendment to v2.1.

It must compare at least three scientifically defensible options:

### Option A — larger fixed model-screened candidate window

- draw a NEW untouched candidate window from the remaining TermiGen universe;
- freeze identities before outcomes;
- use the same target model/scaffold;
- screen all candidates;
- choose medium-difficulty tasks under a prespecified rule.

Discuss:
- candidate count required;
- expected screening cost;
- contamination/selection risk;
- whether previous v2.1 outcomes may be used only to set the new sample-size design.

### Option B — capability-calibrated task generation / environment curriculum

Use the broader research idea:
Adaptive Environment / Learning-Value-Aware Task Generation.

Design a model-free or pre-registered generator/sampler that deliberately targets tasks near the model's competence boundary.

Must preserve:
- held-out confirmatory tasks;
- no reward cherry-picking in the final evaluation set;
- no blind-set leakage.

### Option C — scaffold-horizon calibration before task screening

Because the current scaffold caps at 4 turns, evaluate whether a NEW protocol should first freeze/validate a longer horizon or different interaction budget on DEV-only tasks before screening a new formal train pool.

This must be a separate protocol version.
Do not retrospectively reinterpret v2.1.

### Required recommendation

The proposal should recommend ONE next protocol for Supervisor review, with:
- exact scientific question;
- what is frozen before outcomes;
- what data is DEV/calibration vs train vs blind;
- stopping rule;
- computational cost;
- risk of researcher degrees of freedom;
- how it preserves the original Hierarchical-vs-Hindsight estimand.

Do not execute the recommendation until Supervisor approval.

---

## 6. Optional statistical sanity analysis — no new model calls

Using only the completed 48×8 screen:

- report a simple uncertainty interval for the aggregate rollout success rate;
- report task-level success-count distribution;
- estimate, clearly labeled as exploratory, how implausible it would be to obtain six 2..6/8 qualifiers under the observed empirical difficulty mix.

Do not use this to alter v2.1.

---

## 7. Deliverables

Required:

- `docs/70_FORMAL_V21_QWEN_TRAINING_SCREEN.md`
- `docs/evidence/formal_v21/formal_v21_train_pool_gate.json`
- `docs/72_FORMAL_V21_TRAIN_POOL_DIAGNOSIS.md`
- `docs/evidence/formal_v21/formal_v21_train_pool_diagnosis.json`
- `docs/73_FORMAL_V22_TRAIN_POOL_CALIBRATION_PROPOSAL.md`

Commit/push all completed closeout/diagnosis/proposal artifacts.

---

## 8. Final status

Expected current Formal v2.1 final status:

`BLOCKED_TRAIN_POOL`

This is a protocol gate result, NOT:
- `TRAIN_TASKS_FROZEN`;
- algorithm failure;
- RLSD failure;
- Hindsight failure;
- hierarchical-credit failure.

No formal training is authorized.
